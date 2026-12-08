-- Disposable test schema for the proposed migration shape. No Alembic revision is reserved.
CREATE TABLE memory_retrieval_snapshots (
 id uuid PRIMARY KEY,
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 captured_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL CHECK (expires_at > captured_at),
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 manifest jsonb NOT NULL CHECK (jsonb_typeof(manifest) = 'object'),
 FOREIGN KEY (patient_id,study_id) REFERENCES patients(id,study_id)
);
CREATE INDEX memory_snapshot_scope_expiry ON memory_retrieval_snapshots
 (study_id,patient_id,expires_at);
ALTER TABLE memory_retrieval_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_retrieval_snapshots FORCE ROW LEVEL SECURITY;
CREATE POLICY memory_snapshot_read ON memory_retrieval_snapshots FOR SELECT
 USING (public.t1d_has_access(study_id,patient_id,false));
CREATE POLICY memory_snapshot_capture ON memory_retrieval_snapshots FOR INSERT
 WITH CHECK (public.t1d_has_access(study_id,patient_id,false)
   AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=study_id AND s.synthetic));
GRANT SELECT,INSERT ON memory_retrieval_snapshots TO t1d_runtime;
