CREATE TABLE forecast_manifests (
 id uuid PRIMARY KEY,
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 captured_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL CHECK (expires_at = captured_at + interval '24 hours'),
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 manifest jsonb NOT NULL CHECK (
   jsonb_typeof(manifest) = 'object' AND octet_length(manifest::text) <= 65536
 ),
 FOREIGN KEY (patient_id,study_id) REFERENCES patients(id,study_id)
);
CREATE INDEX forecast_manifest_expiry ON forecast_manifests (expires_at);
ALTER TABLE forecast_manifests ENABLE ROW LEVEL SECURITY;
ALTER TABLE forecast_manifests FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_forecast_read ON forecast_manifests FOR SELECT
 USING (public.t1d_has_access(study_id,patient_id,false) AND expires_at > clock_timestamp());
CREATE POLICY scoped_forecast_append ON forecast_manifests FOR INSERT
 WITH CHECK (public.t1d_has_access(study_id,patient_id,false)
 AND expires_at > clock_timestamp()
 AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=forecast_manifests.study_id AND s.synthetic));
GRANT SELECT,INSERT ON forecast_manifests TO t1d_runtime;
CREATE TRIGGER immutable_forecast_manifest BEFORE UPDATE ON forecast_manifests
 FOR EACH ROW EXECUTE FUNCTION public.t1d_immutable();

-- Patient authorization precedes source locks. Source UPDATE takes a conflicting row lock.
CREATE FUNCTION public.t1d_lock_forecast_sources(s uuid,p uuid,ids uuid[]) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.t1d_has_access(s,p,false) OR cardinality(ids) <> 12 THEN
   RETURN false;
 END IF;
 PERFORM ds.source_ref FROM public.data_sources ds
 WHERE ds.study_id=s AND EXISTS (
   SELECT 1 FROM public.event_revisions e WHERE e.study_id=s AND e.patient_id=p
   AND e.kind='cgm' AND e.id=ANY(ids)
   AND (e.source_ref,e.source_version)=(ds.source_ref,ds.source_version)
 )
 ORDER BY ds.source_ref,ds.source_version FOR SHARE;
 RETURN 12 = (
   SELECT count(*) FROM public.event_revisions e JOIN public.data_sources ds
   USING (study_id,source_ref,source_version)
   WHERE e.study_id=s AND e.patient_id=p AND e.kind='cgm' AND e.id=ANY(ids) AND ds.approved
 );
END $$;
REVOKE ALL ON FUNCTION public.t1d_lock_forecast_sources(uuid,uuid,uuid[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.t1d_lock_forecast_sources(uuid,uuid,uuid[]) TO t1d_runtime;

-- Explicit maintenance by the migration administrator. Never grant runtime DELETE.
CREATE FUNCTION public.t1d_cleanup_expired_synthetic_forecasts() RETURNS bigint
LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
DECLARE removed bigint;
BEGIN
 IF current_database() !~ '^t1d_test_[a-f0-9]+$' THEN
   RAISE EXCEPTION 'Cleanup requires a disposable test database';
 END IF;
 DELETE FROM public.forecast_manifests f USING public.research_studies s
 WHERE f.study_id=s.id AND s.synthetic AND f.expires_at<=clock_timestamp();
 GET DIAGNOSTICS removed=ROW_COUNT;
 RETURN removed;
END $$;
REVOKE ALL ON FUNCTION public.t1d_cleanup_expired_synthetic_forecasts() FROM PUBLIC;
