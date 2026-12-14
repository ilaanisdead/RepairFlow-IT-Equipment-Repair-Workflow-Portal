import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RepairflowService } from './services/repairflow.service';
import { JobStatus, JobTicket, User, UserRole } from './services/api.models';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.component.html', // If your file is app.component.html, change this to './app.component.html'
  styleUrl: './app.component.css',   // If your file is app.component.css, change this to './app.component.css'
})
export class AppComponent implements OnInit {
  api = inject(RepairflowService);

  // Auth form state
  authMode = signal<'login' | 'register'>('login');
  email = '';
  password = '';
  fullName = '';
  phone = '';
  role: UserRole = 'client';
  authError = signal('');

  // Dashboard state
  jobs = signal<JobTicket[]>([]);
  technicians = signal<User[]>([]);
  clients = signal<User[]>([]);
  selectedJob = signal<JobTicket | null>(null);
  statusFilter = signal<JobStatus | ''>('');
  bannerMessage = signal('');
  searchQuery = signal('');

  // New Ticket form
  showNewTicketForm = signal(false);
  newDevice = '';
  newSerial = '';
  newIssue = '';
  newEstCost = 0;
  newDeposit = 0;
  newClientId?: number;

  // Update / Assign inputs inside detail drawer
  assignTechId?: number;
  assignNote = '';
  nextStatus: JobStatus = 'diagnosing';
  statusNote = '';
  updatedEstCost?: number;
  updatedDeposit?: number;

  // Computed KPI counters
  stats = computed(() => {
    const list = this.jobs();
    return {
      total: list.length,
      active: list.filter((j) => !['delivered', 'cancelled'].includes(j.status)).length,
      repaired: list.filter((j) => j.status === 'repaired').length,
      revenue: list.reduce((sum, j) => sum + j.deposit_paid_ugx, 0),
    };
  });

  ngOnInit() {
    if (this.api.currentUser()) {
      this.loadDashboardData();
    }
  }

  handleAuth() {
    this.authError.set('');
    if (this.authMode() === 'login') {
      this.api.login(this.email, this.password).subscribe({
        next: () => this.loadDashboardData(),
        error: (err) => this.authError.set(err.error?.detail || 'Login failed'),
      });
    } else {
      this.api
        .register({
          email: this.email,
          password: this.password,
          full_name: this.fullName,
          phone: this.phone || undefined,
          role: this.role,
        })
        .subscribe({
          next: () => {
            this.authMode.set('login');
            this.authError.set('Account created! Sign in below.');
          },
          error: (err) => this.authError.set(err.error?.detail || 'Registration failed'),
        });
    }
  }

  logout() {
    this.api.logout();
    this.jobs.set([]);
    this.selectedJob.set(null);
  }

  loadDashboardData() {
    const filter = this.statusFilter() || undefined;
    this.api.getJobs(filter, this.searchQuery()).subscribe({
      next: (data) => {
        this.jobs.set(data);
        const currentSelected = this.selectedJob();
        if (currentSelected) {
          const refreshed = data.find((j) => j.id === currentSelected.id) || null;
          this.selectedJob.set(refreshed);
        }
      },
    });

    if (this.api.currentUser()?.role === 'admin') {
      this.api.getUsers('technician').subscribe((techs) => this.technicians.set(techs));
      this.api.getUsers('client').subscribe((cls) => this.clients.set(cls));
    }
  }

  submitNewJob() {
    if (!this.newDevice.trim() || !this.newIssue.trim()) return;
    this.api
      .createJob({
        device_name: this.newDevice,
        serial_number: this.newSerial || undefined,
        issue_description: this.newIssue,
        estimated_cost_ugx: Number(this.newEstCost) || 0,
        deposit_paid_ugx: Number(this.newDeposit) || 0,
        client_id: this.newClientId ? Number(this.newClientId) : undefined,
      })
      .subscribe({
        next: (created) => {
          this.showNewTicketForm.set(false);
          this.newDevice = '';
          this.newSerial = '';
          this.newIssue = '';
          this.newEstCost = 0;
          this.newDeposit = 0;
          this.flash(`Ticket ${created.ticket_code} created!`);
          this.loadDashboardData();
        },
        error: (err) => this.flash(err.error?.detail || 'Could not create ticket'),
      });
  }

  openJobDetails(job: JobTicket) {
    this.selectedJob.set(job);
    this.assignTechId = job.technician_id ?? undefined;
    this.assignNote = '';
    this.nextStatus = job.status;
    this.statusNote = '';
    this.updatedEstCost = job.estimated_cost_ugx;
    this.updatedDeposit = job.deposit_paid_ugx;
  }

  submitAssignment() {
    const job = this.selectedJob();
    if (!job || !this.assignTechId) return;
    this.api.assignTechnician(job.id, Number(this.assignTechId), this.assignNote).subscribe({
      next: () => {
        this.flash('Technician assigned');
        this.loadDashboardData();
      },
      error: (err) => this.flash(err.error?.detail || 'Assignment failed'),
    });
  }

  submitStatusUpdate() {
    const job = this.selectedJob();
    if (!job || !this.statusNote.trim()) return;
    this.api
      .updateStatus(job.id, {
        status: this.nextStatus,
        note: this.statusNote,
        estimated_cost_ugx: this.updatedEstCost,
        deposit_paid_ugx: this.updatedDeposit,
      })
      .subscribe({
        next: () => {
          this.statusNote = '';
          this.flash(`Status updated to ${this.nextStatus.toUpperCase()}`);
          this.loadDashboardData();
        },
        error: (err) => this.flash(err.error?.detail || 'Status update blocked'),
      });
  }
  
  downloadPdf(job: JobTicket) {
    this.api.downloadReceiptPdf(job.id).subscribe({
      next: (blob) => {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${job.ticket_code}-receipt.pdf`;
        link.click();
        window.URL.revokeObjectURL(url);
      },
      error: () => this.flash('Could not download PDF receipt'),
    });
  }

  flash(msg: string) {
    this.bannerMessage.set(msg);
    setTimeout(() => this.bannerMessage.set(''), 4000);
  }
}
