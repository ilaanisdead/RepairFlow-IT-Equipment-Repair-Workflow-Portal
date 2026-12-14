import { Injectable, inject, signal } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { tap } from 'rxjs';
import { JobStatus, JobTicket, LoginResponse, User, UserRole } from './api.models';

@Injectable({ providedIn: 'root' })
export class RepairflowService {
  private http = inject(HttpClient);
  private readonly API = 'http://localhost:8001';

  currentUser = signal<User | null>(this.loadStoredUser());

  private loadStoredUser(): User | null {
    const raw = localStorage.getItem('repairflow_user');
    return raw ? JSON.parse(raw) : null;
  }

  login(email: string, password: string) {
    const body = new HttpParams().set('username', email).set('password', password);
    return this.http.post<LoginResponse>(`${this.API}/auth/login`, body).pipe(
      tap((res) => {
        localStorage.setItem('repairflow_token', res.access_token);
        localStorage.setItem('repairflow_user', JSON.stringify(res.user));
        this.currentUser.set(res.user);
      })
    );
  }

  register(payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    role: UserRole;
  }) {
    return this.http.post<User>(`${this.API}/auth/register`, payload);
  }

  logout() {
    localStorage.removeItem('repairflow_token');
    localStorage.removeItem('repairflow_user');
    this.currentUser.set(null);
  }

  getUsers(role?: UserRole) {
    const params = role ? new HttpParams().set('role', role) : undefined;
    return this.http.get<User[]>(`${this.API}/auth/users`, { params });
  }

  getJobs(statusFilter?: JobStatus, search?: string) {
    let params = new HttpParams();
    if (statusFilter) params = params.set('status_filter', statusFilter);
    if (search && search.trim()) params = params.set('search', search.trim());
    return this.http.get<JobTicket[]>(`${this.API}/jobs`, { params });
  }

  downloadReceiptPdf(jobId: number) {
    return this.http.get(`${this.API}/jobs/${jobId}/receipt.pdf`, {
      responseType: 'blob',
    });
  }


  createJob(payload: {
    device_name: string;
    serial_number?: string;
    issue_description: string;
    estimated_cost_ugx: number;
    deposit_paid_ugx: number;
    client_id?: number;
  }) {
    return this.http.post<JobTicket>(`${this.API}/jobs`, payload);
  }

  assignTechnician(jobId: number, technician_id: number, note: string) {
    return this.http.patch<JobTicket>(`${this.API}/jobs/${jobId}/assign`, {
      technician_id,
      note,
    });
  }

  updateStatus(
    jobId: number,
    payload: {
      status: JobStatus;
      note: string;
      estimated_cost_ugx?: number;
      deposit_paid_ugx?: number;
    }
  ) {
    return this.http.patch<JobTicket>(`${this.API}/jobs/${jobId}/status`, payload);
  }
}
