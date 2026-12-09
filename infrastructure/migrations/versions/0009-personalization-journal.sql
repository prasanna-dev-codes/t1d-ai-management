CREATE TABLE personalization_journal (
 candidate_id uuid NOT NULL,
 revision integer NOT NULL CHECK (revision BETWEEN 1 AND 64),
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 actor_id uuid NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 audit_id uuid NOT NULL UNIQUE,
 payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object' AND octet_length(payload::text)<=262144),
 PRIMARY KEY (candidate_id,revision),
 FOREIGN KEY (patient_id,study_id) REFERENCES patients(id,study_id)
);
ALTER TABLE personalization_journal ENABLE ROW LEVEL SECURITY;
ALTER TABLE personalization_journal FORCE ROW LEVEL SECURITY;
CREATE POLICY personalization_read ON personalization_journal FOR SELECT
 USING (public.t1d_has_access(study_id,patient_id,false)
 AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=personalization_journal.study_id AND s.synthetic));
CREATE POLICY personalization_append ON personalization_journal FOR INSERT
 WITH CHECK (public.t1d_has_access(study_id,patient_id,true)
 AND actor_id::text=current_setting('t1d.actor_id',true)
 AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=personalization_journal.study_id AND s.synthetic));
GRANT SELECT,INSERT ON personalization_journal TO t1d_runtime;
CREATE TRIGGER immutable_personalization BEFORE UPDATE ON personalization_journal
 FOR EACH ROW EXECUTE FUNCTION public.t1d_immutable();
