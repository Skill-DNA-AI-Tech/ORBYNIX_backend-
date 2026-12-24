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
