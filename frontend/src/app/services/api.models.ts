export type UserRole = 'admin' | 'technician' | 'client';
export type JobStatus =
  | 'received'
  | 'diagnosing'
  | 'awaiting_parts'
  | 'repaired'
  | 'delivered'
  | 'cancelled';

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone?: string;
  role: UserRole;
  is_active: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface JobLog {
  id: number;
  old_status: JobStatus | null;
  new_status: JobStatus;
  note: string;
  changed_by_id: number | null;
  created_at: string;
}

export interface JobTicket {
  id: number;
  ticket_code: string;
  device_name: string;
  serial_number?: string;
  issue_description: string;
  estimated_cost_ugx: number;
  deposit_paid_ugx: number;
  status: JobStatus;
  client_id: number;
  technician_id: number | null;
  created_at: string;
  updated_at: string;
  logs: JobLog[];
}
