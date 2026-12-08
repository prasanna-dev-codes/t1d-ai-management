CREATE TABLE patient_extensions (
 id uuid PRIMARY KEY,
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 actor_id uuid NOT NULL,
 kind text NOT NULL CHECK (kind IN ('cgm_preview','cgm_commit','product','delivery','profile','context')),
 identity text NOT NULL CHECK (length(identity) BETWEEN 1 AND 128),
 revision integer NOT NULL CHECK (revision > 0),
 supersedes_id uuid,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'
     AND octet_length(payload::text) <= 1048576),
 request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
 key_sha256 text NOT NULL CHECK (key_sha256 ~ '^[0-9a-f]{64}$'),
 FOREIGN KEY (patient_id,study_id) REFERENCES patients(id,study_id),
 UNIQUE (study_id,patient_id,kind,identity,revision),
 UNIQUE (study_id,patient_id,actor_id,kind,key_sha256),
 UNIQUE (id,study_id,patient_id,kind,identity),
 UNIQUE (supersedes_id),
 FOREIGN KEY (supersedes_id,study_id,patient_id,kind,identity)
 REFERENCES patient_extensions(id,study_id,patient_id,kind,identity),
 CHECK ((revision = 1) = (supersedes_id IS NULL))
);
CREATE INDEX patient_extensions_history ON patient_extensions(study_id,patient_id,kind,recorded_at,id);
ALTER TABLE patient_extensions ENABLE ROW LEVEL SECURITY;
ALTER TABLE patient_extensions FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_read ON patient_extensions FOR SELECT
 USING (public.t1d_has_access(study_id,patient_id,false));
CREATE POLICY scoped_append ON patient_extensions FOR INSERT
 WITH CHECK (actor_id::text=current_setting('t1d.actor_id',true)
     AND public.t1d_has_access(study_id,patient_id,true)
     AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=patient_extensions.study_id AND s.synthetic));
GRANT SELECT,INSERT ON patient_extensions TO t1d_runtime;
CREATE TRIGGER immutable_revision BEFORE UPDATE OR DELETE ON patient_extensions
 FOR EACH ROW EXECUTE FUNCTION public.t1d_immutable();
CREATE UNIQUE INDEX one_cancellation_per_plan
 ON patient_extensions (study_id,patient_id,(payload->>'plan_revision'))
 WHERE kind='delivery' AND payload->>'event_kind'='cancelled' AND revision=1;
