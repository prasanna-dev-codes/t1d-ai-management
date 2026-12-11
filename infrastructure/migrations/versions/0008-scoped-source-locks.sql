-- Row locking requires an UPDATE privilege. Keep it inside a bounded, scoped helper.
CREATE FUNCTION public.t1d_lock_scoped_sources(s uuid,p uuid,keys jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE approved_count bigint;
BEGIN
 IF NOT public.t1d_authorize_and_lock(s,p,false) OR keys IS NULL
    OR jsonb_typeof(keys) <> 'array' OR octet_length(keys::text) > 8388608 THEN
   RETURN false;
 END IF;
 IF jsonb_array_length(keys) > 25000 THEN
   RETURN false;
 END IF;
 WITH locked AS MATERIALIZED (
   SELECT ds.approved FROM public.data_sources ds
   JOIN jsonb_to_recordset(keys) AS k(source_ref text,source_version text)
   USING (source_ref,source_version)
   WHERE ds.study_id=s
   ORDER BY ds.source_ref,ds.source_version FOR SHARE OF ds
 )
 SELECT count(*) FILTER (WHERE approved) INTO approved_count FROM locked;
 RETURN approved_count = jsonb_array_length(keys);
END $$;
REVOKE ALL ON FUNCTION public.t1d_lock_scoped_sources(uuid,uuid,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.t1d_lock_scoped_sources(uuid,uuid,jsonb) TO t1d_runtime;
