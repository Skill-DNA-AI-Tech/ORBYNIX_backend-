-- ORBYNIX ONE-SHOT SUPABASE SETUP (Base + Phase 1 + Phase 2)
-- Safe & idempotent: run once in Supabase Dashboard -> SQL Editor.

create table if not exists public.tenants (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null unique,
  created_at timestamptz not null default now()
);

create table if not exists public.customers (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  name text not null,
  status text not null check (status in ('active', 'at_risk', 'inactive')),
  industry text not null,
  health_score integer not null check (health_score between 0 and 100),
  created_at timestamptz not null default now(),
  unique (tenant_id, name)
);

create table if not exists public.tasks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  title text not null,
  status text not null check (status in ('todo', 'in_progress', 'blocked', 'done')),
  priority text not null check (priority in ('low', 'medium', 'high', 'urgent')),
  assignee text not null,
  due_at timestamptz not null,
  created_at timestamptz not null default now(),
  unique (tenant_id, title)
);

create table if not exists public.workspace_members (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  user_id text not null,
  display_name text not null,
  email text not null,
  role text not null check (role in ('owner', 'admin', 'member', 'viewer')),
  created_at timestamptz not null default now(),
  unique (tenant_id, user_id),
  unique (tenant_id, email)
);

create index if not exists customers_tenant_id_idx on public.customers(tenant_id);
create index if not exists tasks_tenant_status_idx on public.tasks(tenant_id, status);
create index if not exists tasks_tenant_due_at_idx on public.tasks(tenant_id, due_at);
create index if not exists workspace_members_tenant_id_idx on public.workspace_members(tenant_id);

alter table public.tenants enable row level security;
alter table public.customers enable row level security;
alter table public.tasks enable row level security;
alter table public.workspace_members enable row level security;

drop policy if exists service_role_tenants on public.tenants;
create policy service_role_tenants on public.tenants for all to service_role using (true) with check (true);
drop policy if exists service_role_customers on public.customers;
create policy service_role_customers on public.customers for all to service_role using (true) with check (true);
drop policy if exists service_role_tasks on public.tasks;
create policy service_role_tasks on public.tasks for all to service_role using (true) with check (true);
drop policy if exists service_role_workspace_members on public.workspace_members;
create policy service_role_workspace_members on public.workspace_members for all to service_role using (true) with check (true);

insert into public.tenants (name, slug)
values ('ORBYNIX Operations', 'orbynix-operations')
on conflict (slug) do update set name = excluded.name;

insert into public.customers (tenant_id, name, status, industry, health_score)
select t.id, v.name, v.status, v.industry, v.health_score
from public.tenants t
cross join (values
  ('Northstar Labs', 'active', 'Technology', 92),
  ('Acme Health', 'at_risk', 'Healthcare', 61),
  ('Brightline Studio', 'active', 'Professional Services', 84),
  ('Harbor & Co', 'active', 'Retail', 77)
) as v(name, status, industry, health_score)
where t.slug = 'orbynix-operations'
on conflict (tenant_id, name) do update set status = excluded.status, industry = excluded.industry, health_score = excluded.health_score;

insert into public.tasks (tenant_id, title, status, priority, assignee, due_at)
select t.id, v.title, v.status, v.priority, v.assignee, v.due_at::timestamptz
from public.tenants t
cross join (values
  ('Complete Northstar Labs QBR follow-up', 'in_progress', 'high', 'Jamie Davis', '2026-12-22T09:00:00Z'),
  ('Protect the Acme Health renewal', 'todo', 'urgent', 'Alex Morgan', '2026-12-23T14:00:00Z'),
  ('Review onboarding flow', 'todo', 'medium', 'Sam Kim', '2026-12-24T10:00:00Z'),
  ('Prepare monthly investor update', 'done', 'medium', 'Alex Morgan', '2026-12-19T16:00:00Z')
) as v(title, status, priority, assignee, due_at)
where t.slug = 'orbynix-operations'
on conflict (tenant_id, title) do update set status = excluded.status, priority = excluded.priority, assignee = excluded.assignee, due_at = excluded.due_at;

insert into public.workspace_members (tenant_id, user_id, display_name, email, role)
select t.id, 'orbynix-owner', 'Alex Morgan', 'owner@orbynix.app', 'owner'
from public.tenants t
where t.slug = 'orbynix-operations'
on conflict (tenant_id, user_id) do update set display_name = excluded.display_name, email = excluded.email, role = excluded.role;


create table if not exists public.channels (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  name text not null,
  channel_type text not null default 'public' check (channel_type in ('public', 'private', 'dm')),
  description text,
  created_at timestamptz not null default now(),
  unique (tenant_id, name)
);

create table if not exists public.channel_members (
  channel_id uuid not null references public.channels(id) on delete cascade,
  user_id text not null,
  created_at timestamptz not null default now(),
  primary key (channel_id, user_id)
);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  channel_id uuid not null references public.channels(id) on delete cascade,
  sender_id text not null,
  sender_name text not null,
  body text not null check (length(body) between 1 and 4000),
  created_at timestamptz not null default now()
);

create table if not exists public.calendar_events (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  title text not null,
  starts_at timestamptz not null,
  ends_at timestamptz not null,
  location text,
  provider text not null default 'internal',
  external_id text,
  created_at timestamptz not null default now()
);

create table if not exists public.integration_connections (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  provider text not null check (provider in ('google_calendar', 'microsoft_calendar', 'gmail', 'outlook', 'slack', 'teams')),
  status text not null default 'not_connected' check (status in ('not_connected', 'pending', 'connected', 'error')),
  account_label text,
  scopes text[] not null default '{}',
  access_token_encrypted text,
  refresh_token_encrypted text,
  created_at timestamptz not null default now(),
  unique (tenant_id, provider)
);

create index if not exists channels_tenant_created_idx on public.channels(tenant_id, created_at);
create index if not exists messages_channel_created_idx on public.messages(channel_id, created_at);
create index if not exists messages_tenant_created_idx on public.messages(tenant_id, created_at);
create index if not exists calendar_events_tenant_start_idx on public.calendar_events(tenant_id, starts_at);
create index if not exists integration_connections_tenant_idx on public.integration_connections(tenant_id);

alter table public.channels enable row level security;
alter table public.channel_members enable row level security;
alter table public.messages enable row level security;
alter table public.calendar_events enable row level security;
alter table public.integration_connections enable row level security;

drop policy if exists service_role_channels on public.channels;
create policy service_role_channels on public.channels for all to service_role using (true) with check (true);
drop policy if exists service_role_channel_members on public.channel_members;
create policy service_role_channel_members on public.channel_members for all to service_role using (true) with check (true);
drop policy if exists service_role_messages on public.messages;
create policy service_role_messages on public.messages for all to service_role using (true) with check (true);
drop policy if exists service_role_calendar_events on public.calendar_events;
create policy service_role_calendar_events on public.calendar_events for all to service_role using (true) with check (true);
drop policy if exists service_role_integrations on public.integration_connections;
create policy service_role_integrations on public.integration_connections for all to service_role using (true) with check (true);

insert into public.channels (tenant_id, name, channel_type, description)
select t.id, v.name, v.channel_type, v.description
from public.tenants t
cross join (values
  ('general', 'public', 'Company-wide announcements and conversation'),
  ('operations', 'public', 'Daily operational coordination'),
  ('customer-success', 'public', 'Customer health, renewals, and follow-ups')
) as v(name, channel_type, description)
where t.slug = 'orbynix-operations'
on conflict (tenant_id, name) do update set description = excluded.description;

insert into public.channel_members (channel_id, user_id)
select c.id, 'orbynix-owner'
from public.channels c
join public.tenants t on t.id = c.tenant_id
where t.slug = 'orbynix-operations'
on conflict do nothing;

insert into public.integration_connections (tenant_id, provider, status, scopes)
select t.id, v.provider, 'not_connected', v.scopes::text[]
from public.tenants t
cross join (values
  ('google_calendar', '{calendar.readonly}'::text),
  ('microsoft_calendar', '{Calendars.Read}'::text),
  ('gmail', '{gmail.readonly}'::text),
  ('outlook', '{Mail.Read}'::text),
  ('slack', '{channels:read,chat:write}'::text),
  ('teams', '{Channel.ReadBasic.All,Chat.ReadWrite}'::text)
) as v(provider, scopes)
where t.slug = 'orbynix-operations'
on conflict (tenant_id, provider) do nothing;


insert into public.workspace_members (tenant_id, user_id, display_name, email, role)
select t.id, 'orbynix-test-member', 'Jamie Davis', 'jamie.test@orbynix.app', 'member'
from public.tenants t
where t.slug = 'orbynix-operations'
on conflict (tenant_id, user_id) do update set display_name = excluded.display_name, email = excluded.email, role = excluded.role;

insert into public.channel_members (channel_id, user_id)
select c.id, 'orbynix-test-member'
from public.channels c
join public.tenants t on t.id = c.tenant_id
where t.slug = 'orbynix-operations'
  and c.channel_type = 'public'
on conflict do nothing;


-- ORBYNIX Phase 1 Migration:
-- Auth linkage, Platform Super Admin, Business Models, Editable Feature Cards,
-- Corporate Defects QA, App Releases, and Immutable Audit Logs.

-- 1. Extend tenants (companies) with business model & lifecycle fields
alter table public.tenants
  add column if not exists business_model text not null default 'corporate_office',
  add column if not exists status text not null default 'active',
  add column if not exists max_members integer not null default 25,
  add column if not exists updated_at timestamptz not null default now();

alter table public.tenants drop constraint if exists tenants_business_model_check;
alter table public.tenants
  add constraint tenants_business_model_check
  check (business_model in (
    'corporate_office',
    'workshop_training',
    'agency_services',
    'retail_inventory',
    'manufacturing',
    'custom'
  ));

alter table public.tenants drop constraint if exists tenants_status_check;
alter table public.tenants
  add constraint tenants_status_check
  check (status in ('active', 'suspended', 'trial'));

-- 2. Strictly locked platform_admins (users can NEVER self-assign Super Admin)
create table if not exists public.platform_admins (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  email text not null unique,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

alter table public.platform_admins enable row level security;
drop policy if exists service_role_platform_admins on public.platform_admins;
create policy service_role_platform_admins on public.platform_admins
  for all to service_role using (true) with check (true);

-- 3. Extend workspace_members to link Supabase Auth users & Corporate Office roles
alter table public.workspace_members
  add column if not exists auth_user_id uuid references auth.users(id) on delete set null,
  add column if not exists full_name text,
  add column if not exists department text,
  add column if not exists status text not null default 'active',
  add column if not exists joined_at timestamptz not null default now();

update public.workspace_members
set full_name = display_name
where full_name is null;

alter table public.workspace_members drop constraint if exists workspace_members_role_check;
alter table public.workspace_members
  add constraint workspace_members_role_check
  check (role in (
    'owner',
    'company_admin',
    'admin',
    'manager',
    'developer',
    'tester',
    'member',
    'viewer'
  ));

alter table public.workspace_members drop constraint if exists workspace_members_status_check;
alter table public.workspace_members
  add constraint workspace_members_status_check
  check (status in ('active', 'invited', 'disabled'));

create unique index if not exists workspace_members_tenant_auth_user_uidx
  on public.workspace_members(tenant_id, auth_user_id)
  where auth_user_id is not null;

create index if not exists workspace_members_auth_user_idx
  on public.workspace_members(auth_user_id)
  where auth_user_id is not null;

-- 4. Master catalog of ORBYNIX feature cards
create table if not exists public.module_catalog (
  key text primary key,
  default_title text not null,
  description text not null,
  category text not null,
  route_web text not null,
  route_mobile text not null,
  default_models_json jsonb not null default '[]'::jsonb,
  sort_order integer not null default 100
);

alter table public.module_catalog enable row level security;
drop policy if exists service_role_module_catalog on public.module_catalog;
create policy service_role_module_catalog on public.module_catalog
  for all to service_role using (true) with check (true);

insert into public.module_catalog (key, default_title, description, category, route_web, route_mobile, default_models_json, sort_order)
values
  ('overview', 'Overview', 'Executive KPIs, priority focus, and live workspace health.', 'core', '/', 'Overview', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 10),
  ('connect_chat', 'Connect Chat', 'Slack/Teams-style real-time channels and threaded messaging.', 'collaboration', '/workspace', 'Workspace', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 20),
  ('projects_tasks', 'Projects & Tasks', 'Sprint tasks, ownership, priority tracking, and status updates.', 'operations', '/tasks', 'Tasks', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 30),
  ('defects_qa', 'Defects & QA', 'Corporate bug lifecycle for Developers, Testers, and Managers.', 'engineering', '/defects', 'Defects', '["corporate_office","agency_services"]'::jsonb, 40),
  ('workshops', 'Workshops', 'Team training sessions, agendas, and knowledge hubs.', 'collaboration', '/workspace', 'Workspace', '["corporate_office","workshop_training"]'::jsonb, 50),
  ('calendar', 'Calendar', 'Shared team schedules, standups, and delivery milestones.', 'collaboration', '/calendar', 'Calendar', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 60),
  ('customers_crm', 'Customers & CRM', 'Accounts, health scores, renewals, and client relationships.', 'growth', '/customers', 'Customers', '["agency_services","retail_inventory","manufacturing"]'::jsonb, 70),
  ('team_members', 'Team Members', 'Company directory, departments, and corporate role assignments.', 'admin', '/workspace', 'Workspace', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 80),
  ('reports', 'Reports', 'Operational metrics, task velocity, and QA summaries.', 'insights', '/', 'Overview', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing"]'::jsonb, 90),
  ('settings', 'Settings', 'Workspace preferences, security, and APK updates.', 'admin', '/settings', 'Settings', '["corporate_office","workshop_training","agency_services","retail_inventory","manufacturing","custom"]'::jsonb, 100),
  ('finance', 'Finance', 'Cash flow, invoices, and operational budgets.', 'business', '/finance', 'Finance', '["agency_services","retail_inventory","manufacturing"]'::jsonb, 110),
  ('inventory', 'Inventory', 'Stock levels, suppliers, and fulfillment signals.', 'business', '/inventory', 'Inventory', '["retail_inventory","manufacturing"]'::jsonb, 120),
  ('hr_attendance', 'HR & Attendance', 'Staff directory, shifts, and attendance logs.', 'business', '/employees', 'Employees', '["retail_inventory","manufacturing"]'::jsonb, 130),
  ('ai_assistant', 'AI Assistant', 'AI co-pilot for summaries, triage, and automation.', 'intelligence', '/ai-assistant', 'AI Assistant', '[]'::jsonb, 140)
on conflict (key) do update set
  default_title = excluded.default_title,
  description = excluded.description,
  category = excluded.category,
  route_web = excluded.route_web,
  route_mobile = excluded.route_mobile,
  default_models_json = excluded.default_models_json,
  sort_order = excluded.sort_order;

-- 5. Per-tenant card configuration managed by Platform Super Admin
create table if not exists public.tenant_module_cards (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  module_key text not null references public.module_catalog(key) on delete cascade,
  is_enabled boolean not null default false,
  custom_title text,
  custom_description text,
  sort_order integer not null default 100,
  can_view boolean not null default true,
  can_create boolean not null default true,
  can_edit boolean not null default true,
  can_delete boolean not null default false,
  updated_by uuid,
  updated_at timestamptz not null default now(),
  unique (tenant_id, module_key)
);

create index if not exists tenant_module_cards_tenant_idx
  on public.tenant_module_cards(tenant_id, sort_order);

alter table public.tenant_module_cards enable row level security;
drop policy if exists service_role_tenant_module_cards on public.tenant_module_cards;
create policy service_role_tenant_module_cards on public.tenant_module_cards
  for all to service_role using (true) with check (true);

-- Seed default Corporate Office cards (+ customers_crm for existing workspace compatibility)
insert into public.tenant_module_cards (
  tenant_id, module_key, is_enabled, sort_order, can_view, can_create, can_edit, can_delete
)
select
  t.id,
  m.key,
  (m.key in ('overview','connect_chat','projects_tasks','defects_qa','workshops','calendar','customers_crm','team_members','reports','settings')),
  m.sort_order,
  true,
  (m.key not in ('reports')),
  (m.key not in ('reports')),
  (m.key in ('projects_tasks','defects_qa','calendar','customers_crm'))
from public.tenants t
cross join public.module_catalog m
on conflict (tenant_id, module_key) do nothing;

-- 6. Corporate Office Defects & QA table
create table if not exists public.defects (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  title text not null,
  description text not null default '',
  severity text not null default 'medium' check (severity in ('low', 'medium', 'high', 'critical')),
  status text not null default 'open' check (status in ('open', 'assigned', 'in_progress', 'fixed', 'retest', 'verified', 'closed', 'reopened')),
  reporter_id text not null,
  reporter_name text not null,
  assignee_name text,
  repro_steps text,
  environment text,
  linked_channel_id uuid references public.channels(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists defects_tenant_status_idx on public.defects(tenant_id, status);
create index if not exists defects_tenant_created_idx on public.defects(tenant_id, created_at desc);

alter table public.defects enable row level security;
drop policy if exists service_role_defects on public.defects;
create policy service_role_defects on public.defects
  for all to service_role using (true) with check (true);

-- 7. Published Android APK releases
create table if not exists public.app_releases (
  id uuid primary key default gen_random_uuid(),
  version_name text not null,
  version_code integer not null unique,
  apk_url text not null,
  sha256 text not null default '',
  file_size_mb numeric(6,2) not null default 0,
  release_notes jsonb not null default '[]'::jsonb,
  is_latest boolean not null default false,
  min_supported_version_code integer not null default 1,
  published_by uuid,
  published_at timestamptz not null default now()
);

create index if not exists app_releases_latest_idx on public.app_releases(is_latest, version_code desc);

alter table public.app_releases enable row level security;
drop policy if exists service_role_app_releases on public.app_releases;
create policy service_role_app_releases on public.app_releases
  for all to service_role using (true) with check (true);

-- 8. Immutable audit logs for sensitive admin & RBAC actions
create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  actor_user_id text not null,
  tenant_id uuid references public.tenants(id) on delete set null,
  action text not null,
  target_type text not null,
  target_id text,
  before_json jsonb,
  after_json jsonb,
  created_at timestamptz not null default now()
);

create index if not exists audit_logs_created_idx on public.audit_logs(created_at desc);
create index if not exists audit_logs_tenant_idx on public.audit_logs(tenant_id, created_at desc);

alter table public.audit_logs enable row level security;
drop policy if exists service_role_audit_logs on public.audit_logs;
create policy service_role_audit_logs on public.audit_logs
  for all to service_role using (true) with check (true);

-- ---------------------------------------------------------------------------
-- REGISTER THE FIRST SUPER ADMIN SAFELY (Run once in Supabase SQL Editor)
-- Never hardcode passwords in code! First create the user in Supabase Auth UI,
-- then execute:
--
--   insert into public.platform_admins (user_id, email, is_active)
--   select id, email, true
--   from auth.users
--   where email = 'your-super-admin@company.com'
--   on conflict (user_id) do update set is_active = true;
-- ---------------------------------------------------------------------------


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
