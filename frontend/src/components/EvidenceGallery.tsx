import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileText, Film, ImageIcon, Trash2 } from "lucide-react";
import { useState } from "react";
import { deleteEvidence, evidenceUrl } from "../api/claims";
import { readableError } from "../api/client";
import type { Evidence } from "../types";
import { formatDateTime, titleCase } from "./common";

const ICONS = { PHOTO: ImageIcon, VIDEO: Film, DOCUMENT: FileText };

/**
 * Lists evidence. Files are private: a viewing link is requested only when
 * someone opens a file, and it expires after a few minutes.
 */
export function EvidenceGallery({
  claimId,
  evidence,
  currentUserId,
}: {
  claimId: number;
  evidence: Evidence[];
  currentUserId?: number;
}) {
  const queryClient = useQueryClient();
  const [previews, setPreviews] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const remove = useMutation({
    mutationFn: (id: number) => deleteEvidence(claimId, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["claim", claimId] }),
    onError: (problem) => setError(readableError(problem)),
  });

  async function open(item: Evidence) {
    setError("");
    try {
      const url = await evidenceUrl(claimId, item.id);
      if (item.category === "PHOTO") {
        setPreviews((current) => ({ ...current, [item.id]: url }));
      } else {
        window.open(url, "_blank", "noopener,noreferrer");
      }
    } catch (problem) {
      setError(readableError(problem));
    }
  }

  if (!evidence.length) return <p className="muted-text">No evidence uploaded yet.</p>;
  return (
    <>
      {error && <div className="form-alert" role="alert">{error}</div>}
      <ul className="evidence-grid">
        {evidence.map((item) => {
          const Icon = ICONS[item.category];
          return (
            <li key={item.id} className="evidence-card">
              {previews[item.id] ? (
                <img src={previews[item.id]} alt={`${titleCase(item.angle ?? "photo")} evidence`} />
              ) : (
                <button type="button" className="evidence-thumb" onClick={() => void open(item)}>
                  <Icon size={22} />
                  <span>{item.category === "PHOTO" ? "Show photo" : "Open file"}</span>
                </button>
              )}
              <div className="evidence-meta">
                <strong title={item.original_filename}>
                  {item.angle ? titleCase(item.angle) : item.original_filename}
                </strong>
                <span>{formatDateTime(item.uploaded_at ?? item.created_at)}</span>
              </div>
              {currentUserId === item.uploaded_by_user_id && (
                <button
                  type="button"
                  className="icon-button row-action row-action-danger evidence-delete"
                  aria-label={`Delete ${item.original_filename}`}
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm("Remove this file from the claim?")) remove.mutate(item.id);
                  }}
                >
                  <Trash2 size={14} />
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
