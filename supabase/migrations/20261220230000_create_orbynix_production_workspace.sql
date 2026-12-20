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
