import { Camera, LoaderCircle, Upload } from "lucide-react";
import { useId, useState } from "react";
import { ACCEPT_BY_CATEGORY, checkFile, uploadEvidence } from "../api/claims";
import { readableError } from "../api/client";
import type { Evidence, EvidenceAngle } from "../types";

const ACCEPT_ALL = [ACCEPT_BY_CATEGORY.PHOTO, ACCEPT_BY_CATEGORY.VIDEO, ACCEPT_BY_CATEGORY.DOCUMENT].join(",");

export function EvidenceUploader({
  claimId,
  angle,
  inspectionId,
  evidenceRequestId,
  label = "Upload files",
  photosOnly = false,
  capture = false,
  compact = false,
  onUploaded,
}: {
  claimId: number;
  angle?: EvidenceAngle;
  inspectionId?: number;
  evidenceRequestId?: number;
  label?: string;
  photosOnly?: boolean;
  capture?: boolean;
  compact?: boolean;
  onUploaded?: (evidence: Evidence) => void;
}) {
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");

  async function handle(files: FileList | null) {
    if (!files?.length) return;
    setError("");
    const list = Array.from(files);
    const problem = list.map(checkFile).find(Boolean);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    try {
      for (const [index, file] of list.entries()) {
        const evidence = await uploadEvidence(claimId, file, {
          angle,
          inspectionId,
          evidenceRequestId,
          onProgress: (fraction) => setProgress((index + fraction) / list.length),
        });
        onUploaded?.(evidence);
      }
    } catch (problem) {
      setError(problem instanceof Error && !("isAxiosError" in problem) ? problem.message : readableError(problem));
    } finally {
      setBusy(false);
      setProgress(0);
    }
  }

  const Icon = capture ? Camera : Upload;
  return (
    <div className={`uploader ${compact ? "uploader-compact" : ""}`}>
      <label htmlFor={id} className={`button ${compact ? "button-table" : "button-secondary"} ${busy ? "is-busy" : ""}`}>
        {busy ? <LoaderCircle size={15} className="spin" /> : <Icon size={15} />}
        <span>{busy ? `Uploading ${Math.round(progress * 100)}%` : label}</span>
      </label>
      <input
        id={id}
        className="visually-hidden"
        type="file"
        multiple={!angle}
        accept={photosOnly ? ACCEPT_BY_CATEGORY.PHOTO : ACCEPT_ALL}
        capture={capture ? "environment" : undefined}
        disabled={busy}
        onChange={(event) => {
          void handle(event.target.files);
          event.target.value = "";
        }}
      />
      {error && <span className="field-error" role="alert">{error}</span>}
    </div>
  );
}
