-- PRATISAAD schema, generated from Backend/app/db/models.py (SQLite). The application creates it by itself; this file is for reading.

CREATE TABLE audit_log (
	id INTEGER NOT NULL, 
	actor VARCHAR(20) NOT NULL, 
	agent VARCHAR(40), 
	model VARCHAR(60), 
	confidence FLOAT, 
	tool VARCHAR(40), 
	record_id VARCHAR(24), 
	policy_rule TEXT, 
	summary TEXT NOT NULL, 
	outcome VARCHAR(10) NOT NULL, 
	trace_id VARCHAR(64), 
	timestamp VARCHAR(32) NOT NULL, 
	prev_hash VARCHAR(64) NOT NULL, 
	hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_audit_log_record_id ON audit_log (record_id);

CREATE TABLE demo_tamper (
	id INTEGER NOT NULL, 
	audit_id INTEGER NOT NULL, 
	original_summary TEXT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (audit_id)
);

CREATE TABLE departments (
	department_id VARCHAR(8) NOT NULL, 
	department_name VARCHAR(120) NOT NULL, 
	service_scope TEXT NOT NULL, 
	jurisdiction_type VARCHAR(60) NOT NULL, 
	jurisdiction_talukas JSON NOT NULL, 
	contact_email_demo VARCHAR(120) NOT NULL, 
	contact_channel VARCHAR(120) NOT NULL, 
	mock_webhook_id VARCHAR(40) NOT NULL, 
	is_real_contact BOOLEAN NOT NULL, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (department_id), 
	UNIQUE (mock_webhook_id)
);

CREATE TABLE draft_events (
	id INTEGER NOT NULL, 
	draft_id VARCHAR(40) NOT NULL, 
	grievance_id VARCHAR(20), 
	kind VARCHAR(20) NOT NULL, 
	note VARCHAR(200) NOT NULL, 
	times INTEGER NOT NULL, 
	at DATETIME NOT NULL, 
	last_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_draft_events_draft_id ON draft_events (draft_id);

CREATE INDEX ix_draft_events_grievance_id ON draft_events (grievance_id);

CREATE TABLE inspections (
	id INTEGER NOT NULL, 
	pattern_key VARCHAR(160) NOT NULL, 
	department_id VARCHAR(8) NOT NULL, 
	taluka VARCHAR(60) NOT NULL, 
	locality VARCHAR(80) NOT NULL, 
	hypothesis TEXT NOT NULL, 
	case_ids JSON NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	note TEXT, 
	finding TEXT, 
	decided_by VARCHAR(60) NOT NULL, 
	due_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (pattern_key)
);

CREATE TABLE phone_codes (
	id INTEGER NOT NULL, 
	phone VARCHAR(15) NOT NULL, 
	purpose VARCHAR(10) NOT NULL, 
	code_hash VARCHAR(200) NOT NULL, 
	attempts INTEGER NOT NULL, 
	used BOOLEAN NOT NULL, 
	expires_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_phone_codes_phone ON phone_codes (phone);

CREATE TABLE photo_readings (
	id VARCHAR(32) NOT NULL, 
	owner INTEGER NOT NULL, 
	data JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_photo_readings_created_at ON photo_readings (created_at);

CREATE INDEX ix_photo_readings_owner ON photo_readings (owner);

CREATE TABLE policy_versions (
	id INTEGER NOT NULL, 
	version VARCHAR(12) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	checksum VARCHAR(64) NOT NULL, 
	snapshot JSON, 
	errors JSON, 
	report JSON, 
	actor VARCHAR(60) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_policy_versions_status ON policy_versions (status);

CREATE INDEX ix_policy_versions_version ON policy_versions (version);

CREATE TABLE saved_drafts (
	id VARCHAR(40) NOT NULL, 
	user_id INTEGER NOT NULL, 
	data JSON NOT NULL, 
	owner_key VARCHAR(64), 
	urgent BOOLEAN NOT NULL, 
	grievance_id VARCHAR(20), 
	reminded_at DATETIME, 
	flagged_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_saved_drafts_owner_key ON saved_drafts (owner_key);

CREATE INDEX ix_saved_drafts_user_id ON saved_drafts (user_id);

CREATE TABLE security_events (
	id VARCHAR(20) NOT NULL, 
	at DATETIME NOT NULL, 
	grievance_id VARCHAR(24), 
	event_type VARCHAR(30) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	severity VARCHAR(10) NOT NULL, 
	actor VARCHAR(20) NOT NULL, 
	actor_ref VARCHAR(60), 
	action VARCHAR(80) NOT NULL, 
	allowed BOOLEAN NOT NULL, 
	reason TEXT NOT NULL, 
	source VARCHAR(40), 
	excerpt VARCHAR(240), 
	policy_version VARCHAR(10), 
	model VARCHAR(60), 
	confidence FLOAT, 
	trace_id VARCHAR(64), 
	PRIMARY KEY (id)
);

CREATE INDEX ix_security_events_at ON security_events (at);

CREATE INDEX ix_security_events_grievance_id ON security_events (grievance_id);

CREATE TABLE users (
	id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	phone VARCHAR(15) NOT NULL, 
	password_hash VARCHAR(200) NOT NULL, 
	phone_verified BOOLEAN, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_phone ON users (phone);

CREATE TABLE webhook_events (
	id INTEGER NOT NULL, 
	webhook_id VARCHAR(40) NOT NULL, 
	payload JSON NOT NULL, 
	received_at DATETIME NOT NULL, 
	status VARCHAR(12), 
	http_status INTEGER, 
	error VARCHAR(80), 
	attempts INTEGER, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_webhook_events_status ON webhook_events (status);

CREATE INDEX ix_webhook_events_webhook_id ON webhook_events (webhook_id);

CREATE TABLE categories (
	category_id VARCHAR(8) NOT NULL, 
	category VARCHAR(120) NOT NULL, 
	subcategory VARCHAR(160) NOT NULL, 
	responsible_department_id VARCHAR(8) NOT NULL, 
	responsible_department VARCHAR(120) NOT NULL, 
	default_assignee VARCHAR(160) NOT NULL, 
	sla_days INTEGER NOT NULL, 
	sensitive BOOLEAN NOT NULL, 
	identity_hiding BOOLEAN NOT NULL, 
	default_priority VARCHAR(10) NOT NULL, 
	auto_resolution_allowed BOOLEAN NOT NULL, 
	policy_note TEXT NOT NULL, 
	PRIMARY KEY (category_id), 
	FOREIGN KEY(responsible_department_id) REFERENCES departments (department_id)
);

CREATE TABLE officers (
	id INTEGER NOT NULL, 
	username VARCHAR(60) NOT NULL, 
	email VARCHAR(120), 
	name VARCHAR(80) NOT NULL, 
	role VARCHAR(10) NOT NULL, 
	department_id VARCHAR(8), 
	talukas JSON NOT NULL, 
	password_hash VARCHAR(200) NOT NULL, 
	level VARCHAR(12), 
	active BOOLEAN NOT NULL, 
	can_view_identity BOOLEAN, 
	last_login_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE UNIQUE INDEX ix_officers_username ON officers (username);

CREATE TABLE security_reviews (
	id INTEGER NOT NULL, 
	event_id VARCHAR(20) NOT NULL, 
	verdict VARCHAR(12) NOT NULL, 
	note VARCHAR(300), 
	"by" VARCHAR(60) NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(event_id) REFERENCES security_events (id)
);

CREATE INDEX ix_security_reviews_event_id ON security_reviews (event_id);

CREATE TABLE history_cases (
	grievance_id VARCHAR(16) NOT NULL, 
	complaint_text TEXT NOT NULL, 
	category_id VARCHAR(8) NOT NULL, 
	department_id VARCHAR(8) NOT NULL, 
	taluka VARCHAR(60) NOT NULL, 
	locality VARCHAR(80) NOT NULL, 
	submission_date DATE NOT NULL, 
	resolution_date DATE, 
	status VARCHAR(20) NOT NULL, 
	resolution_text TEXT NOT NULL, 
	citizen_feedback VARCHAR(40) NOT NULL, 
	priority VARCHAR(10) NOT NULL, 
	sla_days INTEGER NOT NULL, 
	sensitive BOOLEAN NOT NULL, 
	identity_hiding BOOLEAN NOT NULL, 
	resolution_actor VARCHAR(20) NOT NULL, 
	ai_auto_closed BOOLEAN NOT NULL, 
	days_taken INTEGER, 
	breached_sla BOOLEAN, 
	embedding JSON, 
	PRIMARY KEY (grievance_id), 
	FOREIGN KEY(category_id) REFERENCES categories (category_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE TABLE incidents (
	id VARCHAR(16) NOT NULL, 
	category_id VARCHAR(8) NOT NULL, 
	taluka VARCHAR(60) NOT NULL, 
	locality VARCHAR(80), 
	status VARCHAR(20) NOT NULL, 
	confirmed_by_officer BOOLEAN NOT NULL, 
	member_count INTEGER NOT NULL, 
	description TEXT, 
	root_cause TEXT, 
	actions JSON, 
	explanation TEXT, 
	recurs_from VARCHAR(20), 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(category_id) REFERENCES categories (category_id)
);

CREATE TABLE grievances (
	id VARCHAR(20) NOT NULL, 
	citizen_ref VARCHAR(24) NOT NULL, 
	contact VARCHAR(120), 
	user_id INTEGER, 
	channel VARCHAR(16) NOT NULL, 
	language VARCHAR(8) NOT NULL, 
	raw_text TEXT NOT NULL, 
	audio_url VARCHAR(300), 
	image_before VARCHAR(300), 
	image_after VARCHAR(300), 
	description TEXT, 
	category_id VARCHAR(8), 
	confidence FLOAT, 
	taluka VARCHAR(60), 
	locality VARCHAR(80), 
	lat FLOAT, 
	lng FLOAT, 
	place_source VARCHAR(8), 
	urgency VARCHAR(10) NOT NULL, 
	priority_score FLOAT, 
	priority_breakdown JSON, 
	sentiment VARCHAR(20), 
	status VARCHAR(20) NOT NULL, 
	assigned_dept VARCHAR(8), 
	assignee VARCHAR(160), 
	assigned_officer VARCHAR(60), 
	incident_id VARCHAR(16), 
	due_at DATETIME, 
	breach_risk FLOAT, 
	gate_decision VARCHAR(16), 
	gate_rule VARCHAR(40), 
	gate_reason TEXT, 
	resolution_text TEXT, 
	resolution_actor VARCHAR(20), 
	citizen_confirmed BOOLEAN NOT NULL, 
	dispute_count INTEGER NOT NULL, 
	sensitive_signal BOOLEAN, 
	ai_details JSON, 
	duplicate_suggestions JSON, 
	visual JSON, 
	embedding JSON, 
	trace_id VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	resolved_at DATETIME, 
	closed_at DATETIME, 
	policy_version VARCHAR(12), 
	policy_dept VARCHAR(8), 
	answers JSON, 
	pending_fields JSON, 
	submission_key VARCHAR(80), 
	escalation_level INTEGER, 
	escalation_due_at DATETIME, 
	needs_intervention BOOLEAN, 
	evidence JSON, 
	privacy_mode VARCHAR(12), 
	privacy_topics JSON, 
	PRIMARY KEY (id), 
	FOREIGN KEY(category_id) REFERENCES categories (category_id), 
	FOREIGN KEY(assigned_dept) REFERENCES departments (department_id), 
	FOREIGN KEY(incident_id) REFERENCES incidents (id)
);

CREATE INDEX ix_grievances_assigned_officer ON grievances (assigned_officer);

CREATE INDEX ix_grievances_policy_dept ON grievances (policy_dept);

CREATE INDEX ix_grievances_privacy_mode ON grievances (privacy_mode);

CREATE INDEX ix_grievances_user_id ON grievances (user_id);

CREATE UNIQUE INDEX uq_grievance_submission_key ON grievances (submission_key);

CREATE TABLE alerts (
	id INTEGER NOT NULL, 
	type VARCHAR(20) NOT NULL, 
	grievance_id VARCHAR(20), 
	incident_id VARCHAR(16), 
	risk FLOAT, 
	message TEXT NOT NULL, 
	"key" VARCHAR(80), 
	explanation JSON, 
	acknowledged BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id), 
	FOREIGN KEY(incident_id) REFERENCES incidents (id)
);

CREATE INDEX ix_alerts_key ON alerts ("key");

CREATE TABLE anonymous_access (
	verifier VARCHAR(64) NOT NULL, 
	grievance_id VARCHAR(20), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (verifier), 
	UNIQUE (grievance_id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE TABLE case_events (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	"key" VARCHAR(160) NOT NULL, 
	message TEXT NOT NULL, 
	data JSON NOT NULL, 
	at DATETIME NOT NULL, 
	effects_done BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id), 
	UNIQUE ("key")
);

CREATE INDEX ix_case_events_grievance_id ON case_events (grievance_id);

CREATE TABLE case_locations (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	source VARCHAR(8) NOT NULL, 
	lat FLOAT NOT NULL, 
	lng FLOAT NOT NULL, 
	accuracy_m FLOAT, 
	at DATETIME, 
	"by" VARCHAR(60) NOT NULL, 
	differs BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_case_locations_grievance_id ON case_locations (grievance_id);

CREATE TABLE case_messages (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	text TEXT NOT NULL, 
	seen_by VARCHAR(60), 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_case_messages_grievance_id ON case_messages (grievance_id);

CREATE TABLE case_relations (
	id INTEGER NOT NULL, 
	a VARCHAR(20) NOT NULL, 
	b VARCHAR(20) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	note TEXT NOT NULL, 
	"by" VARCHAR(60) NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(a) REFERENCES grievances (id), 
	FOREIGN KEY(b) REFERENCES grievances (id)
);

CREATE INDEX ix_case_relations_a ON case_relations (a);

CREATE INDEX ix_case_relations_b ON case_relations (b);

CREATE TABLE case_tasks (
	id VARCHAR(16) NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	department_id VARCHAR(8) NOT NULL, 
	owner VARCHAR(160) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	depends_on JSON NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	due_at DATETIME NOT NULL, 
	progress INTEGER NOT NULL, 
	progress_note TEXT, 
	loop_stopped BOOLEAN NOT NULL, 
	assigned_officer VARCHAR(60), 
	created_by VARCHAR(60) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME, 
	completed_at DATETIME, 
	description TEXT, 
	priority VARCHAR(10), 
	safety BOOLEAN, 
	verification VARCHAR(10), 
	verified_by VARCHAR(60), 
	verified_at DATETIME, 
	completed_by VARCHAR(60), 
	escalation_level INTEGER, 
	escalation_due_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE INDEX ix_case_tasks_department_id ON case_tasks (department_id);

CREATE INDEX ix_case_tasks_grievance_id ON case_tasks (grievance_id);

CREATE TABLE identity_access (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	officer VARCHAR(60) NOT NULL, 
	purpose VARCHAR(30) NOT NULL, 
	reason VARCHAR(500) NOT NULL, 
	what VARCHAR(20) NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_identity_access_grievance_id ON identity_access (grievance_id);

CREATE TABLE notifications (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	event VARCHAR(30) NOT NULL, 
	channel VARCHAR(16) NOT NULL, 
	language VARCHAR(8) NOT NULL, 
	message TEXT NOT NULL, 
	recipient_masked VARCHAR(80), 
	provider VARCHAR(30) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	error TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_notifications_grievance_id ON notifications (grievance_id);

CREATE TABLE officer_corrections (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	old_category VARCHAR(8), 
	new_category VARCHAR(8) NOT NULL, 
	officer VARCHAR(60) NOT NULL, 
	timestamp DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE TABLE photos (
	id VARCHAR(32) NOT NULL, 
	user_id INTEGER, 
	grievance_id VARCHAR(20), 
	kind VARCHAR(8) NOT NULL, 
	uploaded_by VARCHAR(60) NOT NULL, 
	size INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	taken_at DATETIME, 
	lat FLOAT, 
	lng FLOAT, 
	phash VARCHAR(16), 
	sharpness FLOAT, 
	brightness FLOAT, 
	accuracy_m FLOAT, 
	task_id VARCHAR(16), 
	scene JSON, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_photos_grievance_id ON photos (grievance_id);

CREATE INDEX ix_photos_phash ON photos (phash);

CREATE INDEX ix_photos_task_id ON photos (task_id);

CREATE INDEX ix_photos_user_id ON photos (user_id);

CREATE TABLE protected_identities (
	grievance_id VARCHAR(20) NOT NULL, 
	owner_key VARCHAR(64), 
	sealed TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (grievance_id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_protected_identities_owner_key ON protected_identities (owner_key);

CREATE TABLE status_history (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	old_status VARCHAR(20), 
	new_status VARCHAR(20) NOT NULL, 
	actor VARCHAR(20) NOT NULL, 
	note TEXT, 
	timestamp DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id)
);

CREATE INDEX ix_status_history_grievance_id ON status_history (grievance_id);

CREATE TABLE supports (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	user_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	source VARCHAR(40), 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id), 
	UNIQUE (source)
);

CREATE INDEX ix_supports_grievance_id ON supports (grievance_id);

CREATE INDEX ix_supports_user_id ON supports (user_id);

CREATE TABLE work_orders (
	id VARCHAR(16) NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	department_id VARCHAR(8) NOT NULL, 
	webhook_id VARCHAR(40) NOT NULL, 
	payload JSON NOT NULL, 
	response JSON, 
	status VARCHAR(16) NOT NULL, 
	created_at DATETIME NOT NULL, 
	title VARCHAR(200), 
	instructions TEXT, 
	estimated_days INTEGER, 
	drafted_by VARCHAR(60), 
	completed_at DATETIME, 
	completion_note TEXT, 
	completed_by VARCHAR(60), 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE INDEX ix_work_orders_grievance_id ON work_orders (grievance_id);

CREATE TABLE task_transfers (
	id INTEGER NOT NULL, 
	task_id VARCHAR(16) NOT NULL, 
	from_dept VARCHAR(8) NOT NULL, 
	to_dept VARCHAR(8) NOT NULL, 
	reason TEXT NOT NULL, 
	"by" VARCHAR(60) NOT NULL, 
	progress INTEGER NOT NULL, 
	outcome VARCHAR(10) NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_id) REFERENCES case_tasks (id)
);

CREATE INDEX ix_task_transfers_task_id ON task_transfers (task_id);

CREATE TABLE task_updates (
	id INTEGER NOT NULL, 
	task_id VARCHAR(16) NOT NULL, 
	grievance_id VARCHAR(20) NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	note TEXT NOT NULL, 
	"by" VARCHAR(60) NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_id) REFERENCES case_tasks (id)
);

CREATE INDEX ix_task_updates_grievance_id ON task_updates (grievance_id);

CREATE INDEX ix_task_updates_task_id ON task_updates (task_id);
