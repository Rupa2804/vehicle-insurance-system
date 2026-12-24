import axios from "axios";
import { api } from "./client";
import type {
  AppNotification,
  Assessment,
  Checklist,
  Claim,
  ClaimEvent,
  Evidence,
  EvidenceAngle,
  EvidenceCategory,
  EvidenceRequest,
  Finding,
  Inspection,
  Surveyor,
  VideoSession,
  VideoToken,
} from "../types";

// Claims -------------------------------------------------------------------

export async function getClaim(id: number): Promise<Claim> {
  return (await api.get<Claim>(`/claims/${id}`)).data;
}

export async function setClaimStatus(
  id: number,
  status: "UNDER_REVIEW" | "APPROVED" | "REJECTED",
  reason?: string,
): Promise<Claim> {
  return (await api.patch<Claim>(`/claims/${id}/status`, { status, reason })).data;
}

export async function getTimeline(claimId: number): Promise<ClaimEvent[]> {
  return (await api.get<ClaimEvent[]>(`/claims/${claimId}/timeline`)).data;
}

export async function getClaimInspections(claimId: number): Promise<Inspection[]> {
  return (await api.get<Inspection[]>(`/inspections/claim/${claimId}`)).data;
}

export async function getClaimAssessments(claimId: number): Promise<Assessment[]> {
  return (await api.get<Assessment[]>(`/damage-assessments/claim/${claimId}`)).data;
}

export async function approveAssessment(id: number, approvedCost: string): Promise<Assessment> {
  return (
    await api.post<Assessment>(`/damage-assessments/${id}/approve`, {
      approved_cost: approvedCost,
    })
  ).data;
}

export async function listSurveyors(): Promise<Surveyor[]> {
  return (await api.get<Surveyor[]>("/surveyors/", { params: { limit: 100 } })).data;
}

// Evidence ------------------------------------------------------------------

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp", "image/heic"];
const VIDEO_TYPES = ["video/mp4", "video/quicktime"];

export const ACCEPT_BY_CATEGORY: Record<EvidenceCategory, string> = {
  PHOTO: PHOTO_TYPES.join(","),
  VIDEO: VIDEO_TYPES.join(","),
  DOCUMENT: "application/pdf",
};

export const MAX_BYTES: Record<EvidenceCategory, number> = {
  PHOTO: 10 * 1024 * 1024,
  // Matches the server limit; Supabase's free plan caps files at 50 MB.
  VIDEO: 50 * 1024 * 1024,
  DOCUMENT: 15 * 1024 * 1024,
};

export function categoryFor(file: File): EvidenceCategory | null {
  if (PHOTO_TYPES.includes(file.type)) return "PHOTO";
  if (VIDEO_TYPES.includes(file.type)) return "VIDEO";
  if (file.type === "application/pdf") return "DOCUMENT";
  return null;
}

/** Check a file before asking the server for an upload link. */
export function checkFile(file: File): string | null {
  const category = categoryFor(file);
  if (!category) return "Use a JPEG, PNG, WebP or HEIC photo, an MP4 or MOV video, or a PDF.";
  if (file.size > MAX_BYTES[category]) {
    return `${category === "PHOTO" ? "Photos" : category === "VIDEO" ? "Videos" : "Documents"} must be ${MAX_BYTES[category] / (1024 * 1024)} MB or smaller.`;
  }
  return null;
}

export interface UploadOptions {
  angle?: EvidenceAngle;
  inspectionId?: number;
  evidenceRequestId?: number;
  onProgress?: (fraction: number) => void;
}

/**
 * Upload one file: ask the API for a signed link, send the file straight to
 * storage, then ask the API to confirm it. The storage key never reaches the
 * browser; the signed link only allows this one upload for a few minutes.
 */
export async function uploadEvidence(
  claimId: number,
  file: File,
  options: UploadOptions = {},
): Promise<Evidence> {
  const problem = checkFile(file);
  if (problem) throw new Error(problem);
  const { data: ticket } = await api.post<{
    evidence: Evidence;
    upload_url: string;
    method: "PUT";
  }>(`/claims/${claimId}/evidence/upload-url`, {
    category: categoryFor(file),
    angle: options.angle ?? null,
    filename: file.name,
    content_type: file.type,
    size_bytes: file.size,
    inspection_id: options.inspectionId ?? null,
    evidence_request_id: options.evidenceRequestId ?? null,
  });
  await axios.put(ticket.upload_url, file, {
    headers: { "Content-Type": file.type, "x-upsert": "false" },
    timeout: 10 * 60_000,
    onUploadProgress: (event) => {
      if (event.total) options.onProgress?.(event.loaded / event.total);
    },
  });
  const { data } = await api.post<Evidence>(
    `/claims/${claimId}/evidence/${ticket.evidence.id}/confirm`,
  );
  return data;
}

export async function listEvidence(claimId: number): Promise<Evidence[]> {
  return (await api.get<Evidence[]>(`/claims/${claimId}/evidence`)).data;
}

export async function evidenceUrl(claimId: number, evidenceId: number): Promise<string> {
  return (
    await api.get<{ url: string }>(`/claims/${claimId}/evidence/${evidenceId}/url`)
  ).data.url;
}

export async function deleteEvidence(claimId: number, evidenceId: number): Promise<void> {
  await api.delete(`/claims/${claimId}/evidence/${evidenceId}`);
}

export async function listEvidenceRequests(claimId: number): Promise<EvidenceRequest[]> {
  return (await api.get<EvidenceRequest[]>(`/claims/${claimId}/evidence-requests`)).data;
}

export async function createEvidenceRequest(
  claimId: number,
  body: { message: string; required_angles: EvidenceAngle[]; due_date?: string | null },
): Promise<EvidenceRequest> {
  return (await api.post<EvidenceRequest>(`/claims/${claimId}/evidence-requests`, body)).data;
}

export async function fulfilEvidenceRequest(id: number): Promise<EvidenceRequest> {
  return (await api.post<EvidenceRequest>(`/evidence-requests/${id}/fulfil`)).data;
}

export async function cancelEvidenceRequest(id: number): Promise<EvidenceRequest> {
  return (await api.post<EvidenceRequest>(`/evidence-requests/${id}/cancel`)).data;
}

// Inspections ---------------------------------------------------------------

export async function getInspection(id: number): Promise<Inspection> {
  return (await api.get<Inspection>(`/inspections/${id}`)).data;
}

export async function startSelfInspection(claimId: number): Promise<Inspection> {
  return (await api.post<Inspection>(`/claims/${claimId}/self-inspection`)).data;
}

export async function getChecklist(inspectionId: number): Promise<Checklist> {
  return (await api.get<Checklist>(`/inspections/${inspectionId}/checklist`)).data;
}

export async function submitSelfInspection(inspectionId: number): Promise<Inspection> {
  return (await api.post<Inspection>(`/inspections/${inspectionId}/submit`)).data;
}

export async function requestRemoteInspection(
  claimId: number,
  body: { surveyor_id?: number | null; scheduled_start?: string | null; notes?: string | null },
): Promise<Inspection> {
  return (
    await api.post<Inspection>(`/claims/${claimId}/remote-inspection-requests`, body)
  ).data;
}

export async function assignInspection(
  inspectionId: number,
  body: { surveyor_id: number; scheduled_start?: string | null },
): Promise<Inspection> {
  return (await api.post<Inspection>(`/inspections/${inspectionId}/assign`, body)).data;
}

export async function cancelInspection(inspectionId: number): Promise<Inspection> {
  return (await api.patch<Inspection>(`/inspections/${inspectionId}`, { status: "CANCELLED" })).data;
}

export async function listFindings(inspectionId: number): Promise<Finding[]> {
  return (await api.get<Finding[]>(`/inspections/${inspectionId}/findings`)).data;
}

export type FindingInput = Omit<Finding, "id" | "inspection_id">;

export async function addFinding(inspectionId: number, body: FindingInput): Promise<Finding> {
  return (await api.post<Finding>(`/inspections/${inspectionId}/findings`, body)).data;
}

export async function deleteFinding(inspectionId: number, findingId: number): Promise<void> {
  await api.delete(`/inspections/${inspectionId}/findings/${findingId}`);
}

export async function submitReport(
  inspectionId: number,
  body: { findings_summary: string; recommendation: string; vehicle_condition?: string | null },
): Promise<Inspection> {
  return (await api.post<Inspection>(`/inspections/${inspectionId}/report`, body)).data;
}

// Video ---------------------------------------------------------------------

export async function listVideoSessions(inspectionId: number): Promise<VideoSession[]> {
  return (await api.get<VideoSession[]>(`/inspections/${inspectionId}/video-sessions`)).data;
}

export async function createVideoSession(
  inspectionId: number,
  scheduledStart?: string | null,
): Promise<VideoSession> {
  return (
    await api.post<VideoSession>(`/inspections/${inspectionId}/video-sessions`, {
      scheduled_start: scheduledStart ?? null,
    })
  ).data;
}

export async function getVideoToken(sessionId: number): Promise<VideoToken> {
  return (await api.post<VideoToken>(`/video-sessions/${sessionId}/token`)).data;
}

export async function endVideoSession(sessionId: number): Promise<VideoSession> {
  return (await api.post<VideoSession>(`/video-sessions/${sessionId}/end`)).data;
}

export async function cancelVideoSession(sessionId: number): Promise<VideoSession> {
  return (await api.post<VideoSession>(`/video-sessions/${sessionId}/cancel`)).data;
}

// Notifications ---------------------------------------------------------------

export async function listNotifications(unreadOnly = false): Promise<AppNotification[]> {
  return (
    await api.get<AppNotification[]>("/notifications/", {
      params: { unread_only: unreadOnly, limit: 50 },
    })
  ).data;
}

export async function unreadCount(): Promise<number> {
  return (await api.get<{ unread: number }>("/notifications/unread-count")).data.unread;
}

export async function markRead(id: number): Promise<void> {
  await api.post(`/notifications/${id}/read`);
}

export async function markAllRead(): Promise<void> {
  await api.post("/notifications/read-all");
}
