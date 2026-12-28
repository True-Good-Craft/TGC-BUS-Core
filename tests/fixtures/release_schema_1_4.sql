-- Copyright (C) 2025-2026 True Good Craft
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Release-derived schema for a database first created by BUS Core 1.4.2, 1.4.3
-- or 1.4.4. It holds no data and is not a copy of any real database or backup.
--
-- Evidence that one schema serves all three releases (compared by parse tree at
-- tags v1.4.2, v1.4.3, v1.4.4): the core/appdb model modules, migrate.py,
-- sqlite_patch.py, startup_migrations() and _ensure_schema_upgrades() are
-- identical to each other, and each tag pins SQLAlchemy 2.0.52. The statements
-- below were written out from a startup of that equivalent code on an empty file.
--
-- Frozen on purpose. Do not regenerate it when the current models change: the
-- point is to show what an existing 1.4.x database needs in order to upgrade.

CREATE TABLE auth_audit_events (
    id INTEGER NOT NULL,
    actor_user_id INTEGER,
    action VARCHAR NOT NULL,
    target_type VARCHAR,
    target_id VARCHAR,
    request_id VARCHAR,
    detail_json TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(actor_user_id) REFERENCES auth_users (id)
);

CREATE TABLE auth_recovery_attempts (
    id INTEGER NOT NULL,
    username_norm VARCHAR NOT NULL,
    client_key VARCHAR NOT NULL,
    failed_count INTEGER DEFAULT '0' NOT NULL,
    first_failed_at DATETIME,
    locked_until DATETIME,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_auth_recovery_attempts_user_client UNIQUE (username_norm, client_key)
);

CREATE TABLE auth_recovery_codes (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    code_hash VARCHAR NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    used_at DATETIME,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES auth_users (id)
);

CREATE TABLE auth_role_permissions (
    id INTEGER NOT NULL,
    role_id INTEGER NOT NULL,
    permission VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_auth_role_permissions_role_permission UNIQUE (role_id, permission),
    FOREIGN KEY(role_id) REFERENCES auth_roles (id)
);

CREATE TABLE auth_roles (
    id INTEGER NOT NULL,
    "key" VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    is_system BOOLEAN DEFAULT '1' NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE auth_sessions (
    id INTEGER NOT NULL,
    session_hash VARCHAR NOT NULL,
    user_id INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    expires_at DATETIME NOT NULL,
    last_seen_at DATETIME,
    revoked_at DATETIME,
    user_agent_hash VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES auth_users (id)
);

CREATE TABLE auth_user_roles (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role_id INTEGER NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_auth_user_roles_user_role UNIQUE (user_id, role_id),
    FOREIGN KEY(user_id) REFERENCES auth_users (id),
    FOREIGN KEY(role_id) REFERENCES auth_roles (id)
);

CREATE TABLE auth_users (
    id INTEGER NOT NULL,
    username VARCHAR NOT NULL,
    username_norm VARCHAR NOT NULL,
    display_name VARCHAR,
    email VARCHAR,
    password_hash TEXT NOT NULL,
    password_scheme VARCHAR NOT NULL,
    is_enabled BOOLEAN DEFAULT '1' NOT NULL,
    must_change_password BOOLEAN DEFAULT '0' NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    last_login_at DATETIME,
    PRIMARY KEY (id),
    UNIQUE (username)
);

CREATE TABLE cash_events (
    id INTEGER NOT NULL,
    kind VARCHAR NOT NULL,
    category VARCHAR,
    amount_cents INTEGER NOT NULL,
    item_id INTEGER,
    qty_base INTEGER,
    unit_price_cents INTEGER,
    source_kind VARCHAR,
    source_id VARCHAR,
    related_source_id VARCHAR,
    notes VARCHAR,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(item_id) REFERENCES items (id)
);

CREATE TABLE document_sequences (
    "key" VARCHAR NOT NULL,
    next_number INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY ("key")
);

CREATE TABLE invoice_lines (
    id INTEGER NOT NULL,
    invoice_id INTEGER NOT NULL,
    job_line_id INTEGER,
    item_id INTEGER,
    line_type VARCHAR NOT NULL,
    description TEXT NOT NULL,
    quantity_decimal VARCHAR,
    uom VARCHAR,
    unit_price_cents INTEGER,
    taxable BOOLEAN DEFAULT '1' NOT NULL,
    line_subtotal_cents INTEGER DEFAULT '0' NOT NULL,
    sort_order INTEGER DEFAULT '0' NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_invoice_lines_line_type CHECK (line_type in ('product','service','fee','note')),
    FOREIGN KEY(invoice_id) REFERENCES invoices (id),
    FOREIGN KEY(job_line_id) REFERENCES job_lines (id),
    FOREIGN KEY(item_id) REFERENCES items (id)
);

CREATE TABLE invoices (
    id INTEGER NOT NULL,
    invoice_number VARCHAR NOT NULL,
    contact_id INTEGER NOT NULL,
    job_id INTEGER,
    status VARCHAR DEFAULT 'draft' NOT NULL,
    issue_date DATETIME,
    due_date DATETIME,
    paid_at DATETIME,
    voided_at DATETIME,
    tax_rate_basis_points INTEGER DEFAULT '0' NOT NULL,
    subtotal_cents INTEGER DEFAULT '0' NOT NULL,
    tax_cents INTEGER DEFAULT '0' NOT NULL,
    total_cents INTEGER DEFAULT '0' NOT NULL,
    paid_cash_event_id INTEGER,
    notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_invoices_status CHECK (status in ('draft','issued','paid','void')),
    FOREIGN KEY(contact_id) REFERENCES vendors (id),
    FOREIGN KEY(job_id) REFERENCES jobs (id),
    FOREIGN KEY(paid_cash_event_id) REFERENCES cash_events (id)
);

CREATE TABLE item_batches (
    id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    qty_initial INTEGER NOT NULL,
    qty_remaining INTEGER NOT NULL,
    unit_cost_cents INTEGER NOT NULL,
    source_kind VARCHAR NOT NULL,
    source_id VARCHAR,
    is_oversold BOOLEAN NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(item_id) REFERENCES items (id)
);

CREATE TABLE item_movements (
    id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    batch_id INTEGER,
    qty_change INTEGER NOT NULL,
    unit_cost_cents INTEGER,
    source_kind VARCHAR NOT NULL,
    source_id VARCHAR,
    is_oversold BOOLEAN NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_item_movements_no_mfg_oversell CHECK (NOT (source_kind='manufacturing' AND is_oversold=1)),
    FOREIGN KEY(item_id) REFERENCES items (id),
    FOREIGN KEY(batch_id) REFERENCES item_batches (id)
);

CREATE TABLE items (
    id INTEGER NOT NULL,
    vendor_id INTEGER,
    sku VARCHAR,
    name VARCHAR NOT NULL,
    uom VARCHAR NOT NULL,
    dimension VARCHAR NOT NULL,
    qty_stored INTEGER NOT NULL,
    price FLOAT,
    is_product BOOLEAN DEFAULT '0' NOT NULL,
    is_archived BOOLEAN DEFAULT '0' NOT NULL,
    notes TEXT,
    item_type VARCHAR,
    location VARCHAR,
    created_at DATETIME,
    PRIMARY KEY (id),
    CONSTRAINT ck_items_dimension CHECK (dimension in ('length','area','volume','weight','count')),
    FOREIGN KEY(vendor_id) REFERENCES vendors (id)
);

CREATE TABLE job_events (
    id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    event_type VARCHAR NOT NULL,
    message TEXT NOT NULL,
    source_kind VARCHAR,
    source_id VARCHAR,
    meta TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(job_id) REFERENCES jobs (id)
);

CREATE TABLE job_lines (
    id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    item_id INTEGER,
    recipe_id INTEGER,
    line_type VARCHAR NOT NULL,
    description TEXT NOT NULL,
    qty_base INTEGER,
    display_uom VARCHAR,
    unit_price_cents INTEGER,
    status VARCHAR DEFAULT 'pending' NOT NULL,
    sort_order INTEGER DEFAULT '0' NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_job_lines_line_type CHECK (line_type in ('product','service','fee','note')),
    CONSTRAINT ck_job_lines_status CHECK (status in ('pending','produced','delivered','cancelled')),
    FOREIGN KEY(job_id) REFERENCES jobs (id),
    FOREIGN KEY(item_id) REFERENCES items (id),
    FOREIGN KEY(recipe_id) REFERENCES recipes (id)
);

CREATE TABLE jobs (
    id INTEGER NOT NULL,
    contact_id INTEGER,
    title VARCHAR NOT NULL,
    status VARCHAR DEFAULT 'draft' NOT NULL,
    priority INTEGER DEFAULT '0' NOT NULL,
    due_date DATETIME,
    notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    closed_at DATETIME,
    PRIMARY KEY (id),
    CONSTRAINT ck_jobs_status CHECK (status in ('draft','active','blocked','ready','done','cancelled')),
    FOREIGN KEY(contact_id) REFERENCES vendors (id)
);

CREATE TABLE manufacturing_runs (
    id INTEGER NOT NULL,
    recipe_id INTEGER,
    output_item_id INTEGER NOT NULL,
    output_qty INTEGER NOT NULL,
    status VARCHAR NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    executed_at DATETIME,
    notes TEXT,
    meta TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(recipe_id) REFERENCES recipes (id),
    FOREIGN KEY(output_item_id) REFERENCES items (id)
);

CREATE TABLE recipe_items (
    id INTEGER NOT NULL,
    recipe_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    qty_required INTEGER NOT NULL,
    is_optional BOOLEAN NOT NULL,
    sort_order INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(recipe_id) REFERENCES recipes (id),
    FOREIGN KEY(item_id) REFERENCES items (id)
);

CREATE TABLE recipes (
    id INTEGER NOT NULL,
    name VARCHAR NOT NULL,
    code VARCHAR,
    output_item_id INTEGER NOT NULL,
    output_qty INTEGER NOT NULL,
    archived BOOLEAN DEFAULT 0 NOT NULL,
    notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(output_item_id) REFERENCES items (id)
);

CREATE TABLE vendors (
    id INTEGER NOT NULL,
    name VARCHAR NOT NULL,
    contact VARCHAR,
    role VARCHAR DEFAULT 'contact' NOT NULL,
    is_vendor INTEGER DEFAULT '0' NOT NULL,
    is_org INTEGER,
    organization_id INTEGER,
    meta TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, kind TEXT DEFAULT 'org',
    PRIMARY KEY (id),
    CONSTRAINT uq_vendors_name UNIQUE (name),
    UNIQUE (name),
    FOREIGN KEY(organization_id) REFERENCES vendors (id)
);

CREATE INDEX ix_auth_audit_events_action ON auth_audit_events (action);

CREATE INDEX ix_auth_audit_events_actor_user_id ON auth_audit_events (actor_user_id);

CREATE INDEX ix_auth_recovery_attempts_client_key ON auth_recovery_attempts (client_key);

CREATE INDEX ix_auth_recovery_attempts_username_norm ON auth_recovery_attempts (username_norm);

CREATE UNIQUE INDEX ix_auth_recovery_codes_code_hash ON auth_recovery_codes (code_hash);

CREATE INDEX ix_auth_recovery_codes_user_id ON auth_recovery_codes (user_id);

CREATE INDEX ix_auth_role_permissions_role_id ON auth_role_permissions (role_id);

CREATE UNIQUE INDEX ix_auth_roles_key ON auth_roles ("key");

CREATE UNIQUE INDEX ix_auth_sessions_session_hash ON auth_sessions (session_hash);

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE INDEX ix_auth_user_roles_role_id ON auth_user_roles (role_id);

CREATE INDEX ix_auth_user_roles_user_id ON auth_user_roles (user_id);

CREATE UNIQUE INDEX ix_auth_users_username_norm ON auth_users (username_norm);

CREATE INDEX ix_cash_events_category ON cash_events (category);

CREATE INDEX ix_cash_events_item_id ON cash_events (item_id);

CREATE INDEX ix_cash_events_kind ON cash_events (kind);

CREATE INDEX ix_cash_events_related_source_id ON cash_events (related_source_id);

CREATE INDEX ix_cash_events_source_id ON cash_events (source_id);

CREATE INDEX ix_cash_events_source_kind ON cash_events (source_kind);

CREATE INDEX ix_cash_events_source_kind_source_id ON cash_events(source_kind, source_id);

CREATE UNIQUE INDEX ux_cash_events_invoice_source
                ON cash_events(source_kind, source_id)
                WHERE source_kind='invoice'
;

CREATE INDEX ix_invoice_lines_invoice_id ON invoice_lines (invoice_id);

CREATE INDEX ix_invoice_lines_invoice_sort ON invoice_lines(invoice_id, sort_order, id);

CREATE INDEX ix_invoice_lines_job_line_id ON invoice_lines (job_line_id);

CREATE INDEX ix_invoices_contact_id ON invoices (contact_id);

CREATE INDEX ix_invoices_due_date ON invoices (due_date);

CREATE UNIQUE INDEX ix_invoices_invoice_number ON invoices (invoice_number);

CREATE INDEX ix_invoices_issue_date ON invoices (issue_date);

CREATE INDEX ix_invoices_job_id ON invoices (job_id);

CREATE INDEX ix_invoices_status ON invoices (status);

CREATE UNIQUE INDEX ux_invoices_active_job
                ON invoices(job_id)
                WHERE job_id IS NOT NULL AND status <> 'void'
;

CREATE INDEX ix_item_batches_item_id ON item_batches (item_id);

CREATE INDEX ix_item_movements_item_id ON item_movements (item_id);

CREATE INDEX ix_item_movements_source_id ON item_movements(source_id);

CREATE INDEX ix_item_movements_source_kind_source_id ON item_movements(source_kind, source_id);

CREATE INDEX items_item_type_idx ON items(item_type);

CREATE INDEX ix_items_id ON items (id);

CREATE INDEX ix_job_events_created_at ON job_events (created_at);

CREATE INDEX ix_job_events_job_id ON job_events (job_id);

CREATE INDEX ix_job_lines_job_id ON job_lines (job_id);

CREATE INDEX ix_jobs_contact_id ON jobs (contact_id);

CREATE INDEX ix_jobs_due_date ON jobs (due_date);

CREATE INDEX ix_jobs_status ON jobs (status);

CREATE INDEX ix_recipe_items_item_id ON recipe_items (item_id);

CREATE INDEX ix_recipe_items_recipe_id ON recipe_items (recipe_id);

CREATE INDEX ix_vendors_name ON vendors(name);

CREATE INDEX vendors_is_org_idx ON vendors(is_org);

CREATE INDEX vendors_is_vendor_idx ON vendors(is_vendor);

CREATE INDEX vendors_kind_idx ON vendors(kind);

CREATE INDEX vendors_org_idx  ON vendors(organization_id);

CREATE INDEX vendors_role_idx ON vendors(role);
