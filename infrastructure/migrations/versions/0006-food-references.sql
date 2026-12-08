CREATE TABLE food_references (
 id uuid PRIMARY KEY,
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 actor_id uuid NOT NULL,
 kind text NOT NULL CHECK (kind IN ('food','reference')),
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
 REFERENCES food_references(id,study_id,patient_id,kind,identity),
 CHECK ((revision = 1) = (supersedes_id IS NULL))
);
CREATE INDEX food_references_history ON food_references(study_id,patient_id,kind,recorded_at,id);
ALTER TABLE food_references ENABLE ROW LEVEL SECURITY;
ALTER TABLE food_references FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_read ON food_references FOR SELECT
 USING (public.t1d_has_access(study_id,patient_id,false));
CREATE POLICY scoped_append ON food_references FOR INSERT
 WITH CHECK (actor_id::text=current_setting('t1d.actor_id',true)
     AND public.t1d_has_access(study_id,patient_id,true)
     AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=food_references.study_id AND s.synthetic));
GRANT SELECT,INSERT ON food_references TO t1d_runtime;
CREATE TRIGGER immutable_revision BEFORE UPDATE OR DELETE ON food_references
 FOR EACH ROW EXECUTE FUNCTION public.t1d_immutable();
