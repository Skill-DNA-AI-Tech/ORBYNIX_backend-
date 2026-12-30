-- ORBYNIX Phase 2 Unified Master Workspace Migration
-- Connects: Chat <-> Projects/Tasks <-> QA Defects <-> Calendar <-> CRM <-> Notifications
-- Safe & idempotent: uses IF NOT EXISTS, ADD COLUMN IF NOT EXISTS, and DROP/CREATE policies.

create or replace function public.is_tenant_member(target_tenant uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.workspace_members wm
    where wm.tenant_id = target_tenant
      and wm.auth_user_id = auth.uid()
      and wm.status = 'active'
  );
$$;

alter table public.tenants
  add column if not exists onboarding_completed boolean not null default false,
  add column if not exists sample_data_loaded boolean not null default false;

create table if not exists public.workspace_settings (
  tenant_id uuid primary key references public.tenants(id) on delete cascade,
  logo_url text,
  brand_color text not null default '#2f80ff',
  timezone text not null default 'UTC',
  working_hours_json jsonb not null default '{"start":"09:00","end":"18:00","days":[1,2,3,4,5]}'::jsonb,
  notification_prefs_json jsonb not null default '{"mentions":true,"assignments":true,"status_changes":true,"meetings":true}'::jsonb,
  updated_by text,
  updated_at timestamptz not null default now()
);

alter table public.workspace_settings enable row level security;
drop policy if exists service_role_workspace_settings on public.workspace_settings;
create policy service_role_workspace_settings on public.workspace_settings for all to service_role using (true) with check (true);
drop policy if exists member_read_workspace_settings on public.workspace_settings;
create policy member_read_workspace_settings on public.workspace_settings for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.workspace_invites (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  token text not null unique,
  email text not null,
  full_name text not null,
  role text not null default 'developer' check (role in ('company_admin','manager','developer','tester','member')),
  department text,
  invited_by text not null,
  expires_at timestamptz not null,
  accepted_at timestamptz,
  created_at timestamptz not null default now()
);

create index if not exists workspace_invites_tenant_idx on public.workspace_invites(tenant_id, created_at desc);
alter table public.workspace_invites enable row level security;
drop policy if exists service_role_workspace_invites on public.workspace_invites;
create policy service_role_workspace_invites on public.workspace_invites for all to service_role using (true) with check (true);

alter table public.customers drop constraint if exists customers_status_check;
alter table public.customers
  add constraint customers_status_check
  check (status in ('lead', 'qualified', 'active', 'at_risk', 'churned', 'inactive'));

alter table public.customers
  add column if not exists owner_id uuid references public.workspace_members(id) on delete set null,
  add column if not exists channel_id uuid references public.channels(id) on delete set null,
  add column if not exists next_follow_up_at timestamptz,
  add column if not exists annual_value numeric(12,2) not null default 0,
  add column if not exists is_sample boolean not null default false,
  add column if not exists updated_at timestamptz not null default now();

create table if not exists public.customer_contacts (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  customer_id uuid not null references public.customers(id) on delete cascade,
  name text not null,
  email text,
  phone text,
  title text,
  is_primary boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists customer_contacts_customer_idx on public.customer_contacts(tenant_id, customer_id);
alter table public.customer_contacts enable row level security;
drop policy if exists service_role_customer_contacts on public.customer_contacts;
create policy service_role_customer_contacts on public.customer_contacts for all to service_role using (true) with check (true);
drop policy if exists member_read_customer_contacts on public.customer_contacts;
create policy member_read_customer_contacts on public.customer_contacts for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.customer_notes (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  customer_id uuid not null references public.customers(id) on delete cascade,
  author_id text not null,
  author_name text not null,
  kind text not null default 'note' check (kind in ('note', 'call', 'email', 'meeting')),
  body text not null,
  created_at timestamptz not null default now()
);

create index if not exists customer_notes_customer_idx on public.customer_notes(tenant_id, customer_id, created_at desc);
alter table public.customer_notes enable row level security;
drop policy if exists service_role_customer_notes on public.customer_notes;
create policy service_role_customer_notes on public.customer_notes for all to service_role using (true) with check (true);
drop policy if exists member_read_customer_notes on public.customer_notes;
create policy member_read_customer_notes on public.customer_notes for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.projects (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  name text not null,
  key text not null,
  goal text,
  status text not null default 'active' check (status in ('active', 'planned', 'completed', 'archived')),
  customer_id uuid references public.customers(id) on delete set null,
  channel_id uuid references public.channels(id) on delete set null,
  lead_name text,
  is_sample boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (tenant_id, key)
);

create index if not exists projects_tenant_idx on public.projects(tenant_id, status);
alter table public.projects enable row level security;
drop policy if exists service_role_projects on public.projects;
create policy service_role_projects on public.projects for all to service_role using (true) with check (true);
drop policy if exists member_read_projects on public.projects;
create policy member_read_projects on public.projects for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.sprints (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  project_id uuid not null references public.projects(id) on delete cascade,
  name text not null,
  goal text,
  starts_at timestamptz,
  ends_at timestamptz,
  status text not null default 'planned' check (status in ('planned', 'active', 'completed')),
  created_at timestamptz not null default now()
);

create index if not exists sprints_tenant_project_idx on public.sprints(tenant_id, project_id);
alter table public.sprints enable row level security;
drop policy if exists service_role_sprints on public.sprints;
create policy service_role_sprints on public.sprints for all to service_role using (true) with check (true);
drop policy if exists member_read_sprints on public.sprints;
create policy member_read_sprints on public.sprints for select to authenticated using (public.is_tenant_member(tenant_id));

alter table public.channels
  add column if not exists project_id uuid references public.projects(id) on delete set null,
  add column if not exists customer_id uuid references public.customers(id) on delete set null,
  add column if not exists is_archived boolean not null default false,
  add column if not exists meeting_url text,
  add column if not exists is_sample boolean not null default false;

alter table public.messages
  add column if not exists parent_message_id uuid references public.messages(id) on delete cascade,
  add column if not exists edited_at timestamptz,
  add column if not exists is_deleted boolean not null default false,
  add column if not exists is_pinned boolean not null default false,
  add column if not exists mentions_json jsonb not null default '[]'::jsonb,
  add column if not exists attachments_json jsonb not null default '[]'::jsonb,
  add column if not exists is_sample boolean not null default false;

create index if not exists messages_parent_idx on public.messages(parent_message_id) where parent_message_id is not null;

create table if not exists public.message_reactions (
  message_id uuid not null references public.messages(id) on delete cascade,
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  user_id text not null,
  emoji text not null,
  created_at timestamptz not null default now(),
  primary key (message_id, user_id, emoji)
);

alter table public.message_reactions enable row level security;
drop policy if exists service_role_message_reactions on public.message_reactions;
create policy service_role_message_reactions on public.message_reactions for all to service_role using (true) with check (true);
drop policy if exists member_read_message_reactions on public.message_reactions;
create policy member_read_message_reactions on public.message_reactions for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.channel_reads (
  channel_id uuid not null references public.channels(id) on delete cascade,
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  user_id text not null,
  last_read_at timestamptz not null default now(),
  primary key (channel_id, user_id)
);

alter table public.channel_reads enable row level security;
drop policy if exists service_role_channel_reads on public.channel_reads;
create policy service_role_channel_reads on public.channel_reads for all to service_role using (true) with check (true);

alter table public.tasks
  add column if not exists description text not null default '',
  add column if not exists project_id uuid references public.projects(id) on delete set null,
  add column if not exists sprint_id uuid references public.sprints(id) on delete set null,
  add column if not exists customer_id uuid references public.customers(id) on delete set null,
  add column if not exists channel_id uuid references public.channels(id) on delete set null,
  add column if not exists source_message_id uuid references public.messages(id) on delete set null,
  add column if not exists assignee_id uuid references public.workspace_members(id) on delete set null,
  add column if not exists labels text[] not null default '{}',
  add column if not exists estimate_hours numeric(6,2),
  add column if not exists position integer not null default 0,
  add column if not exists is_sample boolean not null default false,
  add column if not exists updated_at timestamptz not null default now();

create index if not exists tasks_tenant_project_idx on public.tasks(tenant_id, project_id);
create index if not exists tasks_tenant_customer_idx on public.tasks(tenant_id, customer_id);

create table if not exists public.task_subtasks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  task_id uuid not null references public.tasks(id) on delete cascade,
  title text not null,
  is_done boolean not null default false,
  sort_order integer not null default 0,
  created_at timestamptz not null default now()
);

create index if not exists task_subtasks_task_idx on public.task_subtasks(tenant_id, task_id, sort_order);
alter table public.task_subtasks enable row level security;
drop policy if exists service_role_task_subtasks on public.task_subtasks;
create policy service_role_task_subtasks on public.task_subtasks for all to service_role using (true) with check (true);
drop policy if exists member_read_task_subtasks on public.task_subtasks;
create policy member_read_task_subtasks on public.task_subtasks for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.task_dependencies (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  task_id uuid not null references public.tasks(id) on delete cascade,
  depends_on_task_id uuid not null references public.tasks(id) on delete cascade,
  primary key (task_id, depends_on_task_id),
  check (task_id <> depends_on_task_id)
);

alter table public.task_dependencies enable row level security;
drop policy if exists service_role_task_dependencies on public.task_dependencies;
create policy service_role_task_dependencies on public.task_dependencies for all to service_role using (true) with check (true);

alter table public.defects
  add column if not exists project_id uuid references public.projects(id) on delete set null,
  add column if not exists customer_id uuid references public.customers(id) on delete set null,
  add column if not exists linked_task_id uuid references public.tasks(id) on delete set null,
  add column if not exists source_message_id uuid references public.messages(id) on delete set null,
  add column if not exists assignee_id uuid references public.workspace_members(id) on delete set null,
  add column if not exists expected_behavior text,
  add column if not exists actual_behavior text,
  add column if not exists target_date timestamptz,
  add column if not exists is_sample boolean not null default false;

create index if not exists defects_tenant_project_idx on public.defects(tenant_id, project_id);
create index if not exists defects_tenant_customer_idx on public.defects(tenant_id, customer_id);

alter table public.calendar_events
  add column if not exists description text not null default '',
  add column if not exists meeting_url text,
  add column if not exists recurrence_rule text,
  add column if not exists reminder_minutes integer not null default 15,
  add column if not exists customer_id uuid references public.customers(id) on delete set null,
  add column if not exists project_id uuid references public.projects(id) on delete set null,
  add column if not exists source_message_id uuid references public.messages(id) on delete set null,
  add column if not exists is_sample boolean not null default false;

create table if not exists public.event_attendees (
  event_id uuid not null references public.calendar_events(id) on delete cascade,
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  member_user_id text not null,
  member_name text not null,
  rsvp_status text not null default 'pending' check (rsvp_status in ('pending', 'going', 'maybe', 'declined')),
  updated_at timestamptz not null default now(),
  primary key (event_id, member_user_id)
);

alter table public.event_attendees enable row level security;
drop policy if exists service_role_event_attendees on public.event_attendees;
create policy service_role_event_attendees on public.event_attendees for all to service_role using (true) with check (true);
drop policy if exists member_read_event_attendees on public.event_attendees;
create policy member_read_event_attendees on public.event_attendees for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.comments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  entity_type text not null check (entity_type in ('task', 'defect', 'customer', 'event', 'project')),
  entity_id text not null,
  author_id text not null,
  author_name text not null,
  body text not null,
  mentions_json jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists comments_entity_idx on public.comments(tenant_id, entity_type, entity_id, created_at asc);
alter table public.comments enable row level security;
drop policy if exists service_role_comments on public.comments;
create policy service_role_comments on public.comments for all to service_role using (true) with check (true);
drop policy if exists member_read_comments on public.comments;
create policy member_read_comments on public.comments for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.attachments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  entity_type text not null check (entity_type in ('task', 'defect', 'message', 'customer', 'comment')),
  entity_id text not null,
  storage_path text not null,
  public_url text,
  file_name text not null,
  mime_type text not null default 'application/octet-stream',
  size_bytes bigint not null default 0,
  uploaded_by text not null,
  created_at timestamptz not null default now()
);

create index if not exists attachments_entity_idx on public.attachments(tenant_id, entity_type, entity_id);
alter table public.attachments enable row level security;
drop policy if exists service_role_attachments on public.attachments;
create policy service_role_attachments on public.attachments for all to service_role using (true) with check (true);
drop policy if exists member_read_attachments on public.attachments;
create policy member_read_attachments on public.attachments for select to authenticated using (public.is_tenant_member(tenant_id));

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  recipient_user_id text not null,
  actor_name text,
  type text not null check (type in ('mention', 'dm', 'assignment', 'status_change', 'meeting_invite', 'system')),
  title text not null,
  body text not null default '',
  entity_type text,
  entity_id text,
  link_web text not null default '/',
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists notifications_recipient_idx on public.notifications(tenant_id, recipient_user_id, is_read, created_at desc);
alter table public.notifications enable row level security;
drop policy if exists service_role_notifications on public.notifications;
create policy service_role_notifications on public.notifications for all to service_role using (true) with check (true);
drop policy if exists member_read_notifications on public.notifications;
create policy member_read_notifications on public.notifications for select to authenticated using (public.is_tenant_member(tenant_id) and recipient_user_id = auth.uid()::text);

drop policy if exists member_read_messages on public.messages;
create policy member_read_messages on public.messages for select to authenticated using (public.is_tenant_member(tenant_id));
drop policy if exists member_read_tasks on public.tasks;
create policy member_read_tasks on public.tasks for select to authenticated using (public.is_tenant_member(tenant_id));
drop policy if exists member_read_defects on public.defects;
create policy member_read_defects on public.defects for select to authenticated using (public.is_tenant_member(tenant_id));
drop policy if exists member_read_calendar_events on public.calendar_events;
create policy member_read_calendar_events on public.calendar_events for select to authenticated using (public.is_tenant_member(tenant_id));
drop policy if exists member_read_customers on public.customers;
create policy member_read_customers on public.customers for select to authenticated using (public.is_tenant_member(tenant_id));

update public.module_catalog set route_web = '/team', route_mobile = 'Team' where key = 'team_members';
update public.module_catalog set default_models_json = '[]'::jsonb where key in ('finance', 'inventory', 'hr_attendance', 'ai_assistant');
update public.tenant_module_cards set is_enabled = false where module_key in ('finance', 'inventory', 'hr_attendance', 'ai_assistant');
