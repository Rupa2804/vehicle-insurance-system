export type Role =
  | "CUSTOMER"
  | "AGENT"
  | "CLAIMS_OFFICER"
  | "SURVEYOR"
  | "FINANCE"
  | "ADMIN"
  | "MANAGER";

export interface User {
  id: number;
  email: string;
  role: Role;
  customer_id: number | null;
  surveyor_id: number | null;
  is_active: boolean;
  created_at: string;
}

export interface CustomerRegistration {
  name: string;
  email: string;
  password: string;
  phone: string;
  address: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export type RecordData = Record<string, unknown>;

export interface Claim {
  id: number;
  claim_number: string;
  customer_id: number;
  policy_id: number;
  vehicle_id: number;
  accident_id: number;
  claim_type: string;
  claimed_amount: string;
  priority: string;
  description: string | null;
  status: string;
  created_at: string;
}

export interface Inspection {
  id: number;
  claim_id: number;
  surveyor_id: number | null;
  inspection_type: "SELF" | "REMOTE" | "PHYSICAL";
  inspection_date: string;
  scheduled_start: string | null;
  completed_at: string | null;
  vehicle_condition: string | null;
  damage_summary: string | null;
  findings_summary: string | null;
  recommendation: string | null;
  estimated_cost: string | null;
  remarks: string | null;
  status: string;
}

export type EvidenceCategory = "PHOTO" | "VIDEO" | "DOCUMENT";
export type EvidenceAngle =
  | "FRONT" | "REAR" | "LEFT" | "RIGHT" | "CLOSE_UP" | "INTERIOR" | "ODOMETER" | "OTHER";

export interface Evidence {
  id: number;
  claim_id: number;
  inspection_id: number | null;
  evidence_request_id: number | null;
  uploaded_by_user_id: number;
  category: EvidenceCategory;
  angle: EvidenceAngle | null;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  created_at: string;
  uploaded_at: string | null;
}

export interface EvidenceRequest {
  id: number;
  claim_id: number;
  inspection_id: number | null;
  requested_by_user_id: number;
  message: string;
  required_angles: EvidenceAngle[];
  due_date: string | null;
  status: "OPEN" | "FULFILLED" | "CANCELLED";
  created_at: string;
  fulfilled_at: string | null;
}

export interface ChecklistItem {
  angle: EvidenceAngle;
  required: boolean;
  evidence_ids: number[];
  done: boolean;
}

export interface Checklist {
  inspection_id: number;
  inspection_type: string;
  status: string;
  items: ChecklistItem[];
  complete: boolean;
}

export interface Finding {
  id: number;
  inspection_id: number;
  component: string;
  damage_type: string;
  severity: "LOW" | "MODERATE" | "HIGH" | "SEVERE";
  repair_action: "REPAIR" | "REPLACE";
  estimated_cost: string;
  notes: string | null;
  evidence_id: number | null;
}

export interface Assessment {
  id: number;
  claim_id: number;
  inspection_id?: number | null;
  component: string;
  damage_type: string;
  severity: string;
  estimated_cost: string;
  approved_cost: string | null;
  remarks: string | null;
}

export interface VideoSession {
  id: number;
  inspection_id: number;
  room_name: string;
  scheduled_start: string;
  started_at: string | null;
  ended_at: string | null;
  status: "SCHEDULED" | "LIVE" | "ENDED" | "CANCELLED" | "NO_SHOW";
  recording_enabled: boolean;
  created_at: string;
}

export interface VideoToken {
  server_url: string;
  token: string;
  room_name: string;
  identity: string;
  expires_in: number;
  recording: boolean;
}

export interface AppNotification {
  id: number;
  claim_id: number | null;
  event_type: string;
  title: string;
  body: string;
  read_at: string | null;
  created_at: string;
}

export interface ClaimEvent {
  id: number;
  claim_id: number;
  actor_role: string | null;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  details: Record<string, unknown>;
  internal: boolean;
  created_at: string;
}

export interface Surveyor {
  id: number;
  name: string;
  email: string;
  region: string | null;
  specialization: string | null;
  availability_status: string;
  active_claim_count: number;
  max_active_inspections: number;
}
