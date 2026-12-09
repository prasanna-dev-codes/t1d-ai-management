CREATE TABLE synthetic_forecast_receipts (
 id uuid PRIMARY KEY,
 study_id uuid NOT NULL,
 patient_id uuid NOT NULL,
 manifest_id uuid NOT NULL UNIQUE,
 custodian_id uuid NOT NULL,
 expires_at timestamptz NOT NULL,
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object' AND octet_length(payload::text)<=8192),
 FOREIGN KEY (patient_id,study_id) REFERENCES patients(id,study_id)
);
ALTER TABLE synthetic_forecast_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE synthetic_forecast_receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY synthetic_receipt_read ON synthetic_forecast_receipts FOR SELECT
 USING (expires_at > clock_timestamp() AND public.t1d_has_access(study_id,patient_id,false)
 AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=synthetic_forecast_receipts.study_id AND s.synthetic));
CREATE POLICY synthetic_receipt_append ON synthetic_forecast_receipts FOR INSERT
 WITH CHECK (expires_at > clock_timestamp() AND public.t1d_has_access(study_id,patient_id,true)
 AND custodian_id::text=current_setting('t1d.actor_id',true)
 AND EXISTS (SELECT 1 FROM research_studies s WHERE s.id=synthetic_forecast_receipts.study_id AND s.synthetic));
GRANT SELECT,INSERT ON synthetic_forecast_receipts TO t1d_runtime;
CREATE TRIGGER immutable_synthetic_receipts BEFORE UPDATE ON synthetic_forecast_receipts
 FOR EACH ROW EXECUTE FUNCTION public.t1d_immutable();
