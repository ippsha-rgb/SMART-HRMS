-- =============================================================================
-- Smart HRMS - AI-Powered Multi-Company Human Resource Management System
-- Normalized MySQL 8.0 Database Schema
-- Charset: utf8mb4 / InnoDB
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `smart_hrms`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `smart_hrms`;

-- 1. companies (Multi-tenant workspace & settings)
CREATE TABLE IF NOT EXISTS `companies` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_code` VARCHAR(32) NOT NULL UNIQUE,
    `name` VARCHAR(180) NOT NULL,
    `industry` VARCHAR(100) NULL,
    `email` VARCHAR(180) NOT NULL,
    `phone` VARCHAR(40) NULL,
    `website` VARCHAR(255) NULL,
    `address` TEXT NULL,
    `timezone` VARCHAR(64) NOT NULL DEFAULT 'UTC',
    `currency` VARCHAR(10) NOT NULL DEFAULT 'USD',
    `work_start_time` TIME NOT NULL DEFAULT '09:00:00',
    `work_end_time` TIME NOT NULL DEFAULT '18:00:00',
    `grace_period_minutes` INT NOT NULL DEFAULT 15,
    `overtime_after_minutes` INT NOT NULL DEFAULT 480,
    `working_days_json` JSON NULL,
    `holidays_json` JSON NULL,
    `payroll_settings_json` JSON NULL,
    -- Isolated Exadel CompreFace collection per company (API key stored encrypted)
    `compreface_base_url` VARCHAR(255) NULL,
    `compreface_api_key_encrypted` TEXT NULL,
    `face_similarity_threshold` DECIMAL(4,3) NOT NULL DEFAULT 0.800,
    `face_require_liveness` TINYINT(1) NOT NULL DEFAULT 0,
    `allow_manual_attendance_fallback` TINYINT(1) NOT NULL DEFAULT 1,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_companies_code` (`company_code`),
    INDEX `idx_companies_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. roles
CREATE TABLE IF NOT EXISTS `roles` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `name` VARCHAR(50) NOT NULL UNIQUE,
    `display_name` VARCHAR(100) NOT NULL,
    `description` VARCHAR(255) NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. permissions
CREATE TABLE IF NOT EXISTS `permissions` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `code` VARCHAR(100) NOT NULL UNIQUE,
    `module` VARCHAR(60) NOT NULL,
    `description` VARCHAR(255) NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. role_permissions (junction table)
CREATE TABLE IF NOT EXISTS `role_permissions` (
    `role_id` INT NOT NULL,
    `permission_id` INT NOT NULL,
    PRIMARY KEY (`role_id`, `permission_id`),
    CONSTRAINT `fk_rp_role` FOREIGN KEY (`role_id`) REFERENCES `roles`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_rp_permission` FOREIGN KEY (`permission_id`) REFERENCES `permissions`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. users (scoped to company_id)
CREATE TABLE IF NOT EXISTS `users` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `email` VARCHAR(180) NOT NULL UNIQUE,
    `full_name` VARCHAR(150) NOT NULL,
    `password_hash` VARCHAR(255) NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'pending_activation', -- pending_activation, active, inactive, suspended
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `is_activated` TINYINT(1) NOT NULL DEFAULT 0,
    `activation_token_hash` VARCHAR(255) NULL,
    `activation_expires_at` DATETIME NULL,
    `reset_token_hash` VARCHAR(255) NULL,
    `reset_expires_at` DATETIME NULL,
    `last_login_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_users_company` (`company_id`),
    INDEX `idx_users_status` (`status`),
    CONSTRAINT `fk_users_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. user_roles
CREATE TABLE IF NOT EXISTS `user_roles` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NOT NULL,
    `role_id` INT NOT NULL,
    `company_id` INT NOT NULL,
    `assigned_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_user_role_company` (`user_id`, `role_id`, `company_id`),
    INDEX `idx_ur_company` (`company_id`),
    CONSTRAINT `fk_ur_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ur_role` FOREIGN KEY (`role_id`) REFERENCES `roles`(`id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_ur_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. departments
CREATE TABLE IF NOT EXISTS `departments` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `name` VARCHAR(120) NOT NULL,
    `code` VARCHAR(30) NULL,
    `description` TEXT NULL,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_dept_company_name` (`company_id`, `name`),
    INDEX `idx_departments_company` (`company_id`),
    CONSTRAINT `fk_departments_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. designations
CREATE TABLE IF NOT EXISTS `designations` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `department_id` INT NULL,
    `title` VARCHAR(120) NOT NULL,
    `level` VARCHAR(50) NULL,
    `description` TEXT NULL,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_desig_company_title` (`company_id`, `title`),
    INDEX `idx_designations_company` (`company_id`),
    CONSTRAINT `fk_designations_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_designations_dept` FOREIGN KEY (`department_id`) REFERENCES `departments`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. employees
CREATE TABLE IF NOT EXISTS `employees` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `user_id` INT NULL UNIQUE,
    `employee_code` VARCHAR(50) NOT NULL,
    `full_name` VARCHAR(150) NOT NULL,
    `email` VARCHAR(180) NOT NULL,
    `phone` VARCHAR(40) NULL,
    `date_of_birth` DATE NULL,
    `gender` VARCHAR(30) NULL,
    `address` TEXT NULL,
    `department_id` INT NULL,
    `designation_id` INT NULL,
    `joining_date` DATE NOT NULL,
    `employment_type` VARCHAR(40) NOT NULL DEFAULT 'full_time', -- full_time, part_time, contract, intern
    `employment_status` VARCHAR(40) NOT NULL DEFAULT 'active', -- active, probation, on_leave, resigned, terminated, inactive
    `reporting_manager_id` INT NULL,
    `profile_photo_path` VARCHAR(255) NULL,
    `emergency_contact` VARCHAR(150) NULL,
    `employment_history_json` JSON NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_emp_company_code` (`company_id`, `employee_code`),
    UNIQUE KEY `uq_emp_company_email` (`company_id`, `email`),
    INDEX `idx_emp_company_status` (`company_id`, `employment_status`),
    INDEX `idx_emp_department` (`department_id`),
    CONSTRAINT `fk_emp_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_emp_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_emp_dept` FOREIGN KEY (`department_id`) REFERENCES `departments`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_emp_desig` FOREIGN KEY (`designation_id`) REFERENCES `designations`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_emp_manager` FOREIGN KEY (`reporting_manager_id`) REFERENCES `employees`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 10. face_profiles (NO raw biometric images stored; references CompreFace subject ID only)
CREATE TABLE IF NOT EXISTS `face_profiles` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL UNIQUE,
    `compreface_subject_id` VARCHAR(150) NOT NULL UNIQUE,
    `compreface_image_id` VARCHAR(120) NULL,
    `registration_status` VARCHAR(40) NOT NULL DEFAULT 'not_registered',
    -- not_registered, pending, registered, verification_failed, revoked
    `hr_authorized` TINYINT(1) NOT NULL DEFAULT 1,
    `consent_given` TINYINT(1) NOT NULL DEFAULT 0,
    `consent_version` VARCHAR(32) NULL,
    `consent_given_at` DATETIME NULL,
    `consent_ip` VARCHAR(64) NULL,
    `registered_at` DATETIME NULL,
    `last_verification_at` DATETIME NULL,
    `last_verification_status` VARCHAR(40) NULL,
    `last_similarity_score` DECIMAL(5,4) NULL,
    `failed_attempts` INT NOT NULL DEFAULT 0,
    `revoked_at` DATETIME NULL,
    `revoked_reason` VARCHAR(255) NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_face_company_status` (`company_id`, `registration_status`),
    CONSTRAINT `fk_face_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_face_employee` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 11. attendance
CREATE TABLE IF NOT EXISTS `attendance` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `attendance_date` DATE NOT NULL,
    `check_in_time` DATETIME NULL,
    `check_out_time` DATETIME NULL,
    `check_in_method` VARCHAR(30) NOT NULL DEFAULT 'face', -- face, manual_hr, correction
    `check_out_method` VARCHAR(30) NULL,
    `check_in_similarity` DECIMAL(5,4) NULL,
    `check_out_similarity` DECIMAL(5,4) NULL,
    `liveness_verified` TINYINT(1) NOT NULL DEFAULT 0,
    `status` VARCHAR(30) NOT NULL DEFAULT 'present', -- present, late, absent, half_day, on_leave
    `late_minutes` INT NOT NULL DEFAULT 0,
    `early_departure_minutes` INT NOT NULL DEFAULT 0,
    `work_minutes` INT NOT NULL DEFAULT 0,
    `overtime_minutes` INT NOT NULL DEFAULT 0,
    `remarks` TEXT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_attendance_emp_date` (`company_id`, `employee_id`, `attendance_date`),
    INDEX `idx_att_company_date` (`company_id`, `attendance_date`),
    CONSTRAINT `fk_att_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_att_employee` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 12. attendance_corrections
CREATE TABLE IF NOT EXISTS `attendance_corrections` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `attendance_id` INT NULL,
    `attendance_date` DATE NOT NULL,
    `requested_check_in` DATETIME NULL,
    `requested_check_out` DATETIME NULL,
    `reason` TEXT NOT NULL,
    `request_type` VARCHAR(40) NOT NULL DEFAULT 'correction', -- correction, face_fallback
    `status` VARCHAR(30) NOT NULL DEFAULT 'pending', -- pending, approved, rejected
    `reviewed_by_user_id` INT NULL,
    `review_notes` TEXT NULL,
    `reviewed_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_att_corr_company_status` (`company_id`, `status`),
    CONSTRAINT `fk_att_corr_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_att_corr_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_att_corr_att` FOREIGN KEY (`attendance_id`) REFERENCES `attendance`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_att_corr_reviewer` FOREIGN KEY (`reviewed_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 13. leave_types
CREATE TABLE IF NOT EXISTS `leave_types` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `name` VARCHAR(80) NOT NULL,
    `code` VARCHAR(20) NOT NULL,
    `annual_quota` INT NOT NULL DEFAULT 12,
    `is_paid` TINYINT(1) NOT NULL DEFAULT 1,
    `carry_forward_limit` INT NOT NULL DEFAULT 0,
    `requires_approval` TINYINT(1) NOT NULL DEFAULT 1,
    `description` TEXT NULL,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_leave_type_company_code` (`company_id`, `code`),
    CONSTRAINT `fk_lt_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 14. leave_balances
CREATE TABLE IF NOT EXISTS `leave_balances` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `leave_type_id` INT NOT NULL,
    `year` INT NOT NULL,
    `allocated_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `used_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `pending_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_lb_emp_type_year` (`company_id`, `employee_id`, `leave_type_id`, `year`),
    CONSTRAINT `fk_lb_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_lb_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_lb_type` FOREIGN KEY (`leave_type_id`) REFERENCES `leave_types`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 15. leave_requests
CREATE TABLE IF NOT EXISTS `leave_requests` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `leave_type_id` INT NOT NULL,
    `start_date` DATE NOT NULL,
    `end_date` DATE NOT NULL,
    `total_days` DECIMAL(5,1) NOT NULL,
    `reason` TEXT NOT NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'pending', -- pending, approved, rejected, cancelled
    `approved_by_user_id` INT NULL,
    `approval_notes` TEXT NULL,
    `decided_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_lr_company_status` (`company_id`, `status`),
    INDEX `idx_lr_emp_dates` (`employee_id`, `start_date`, `end_date`),
    CONSTRAINT `fk_lr_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_lr_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_lr_type` FOREIGN KEY (`leave_type_id`) REFERENCES `leave_types`(`id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_lr_approver` FOREIGN KEY (`approved_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 16. salary_structures
CREATE TABLE IF NOT EXISTS `salary_structures` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL UNIQUE,
    `basic_salary` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `hra_allowance` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `transport_allowance` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `other_allowances` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `tax_deduction` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `pf_deduction` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `other_deductions` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `overtime_hourly_rate` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    `currency` VARCHAR(10) NOT NULL DEFAULT 'USD',
    `effective_from` DATE NOT NULL,
    `bank_name` VARCHAR(120) NULL,
    `bank_account_last4` VARCHAR(10) NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_ss_company` (`company_id`),
    CONSTRAINT `fk_ss_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ss_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 17. payroll
CREATE TABLE IF NOT EXISTS `payroll` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `pay_month` INT NOT NULL, -- 1..12
    `pay_year` INT NOT NULL,
    `working_days` INT NOT NULL DEFAULT 22,
    `present_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `paid_leave_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `unpaid_absent_days` DECIMAL(5,1) NOT NULL DEFAULT 0,
    `overtime_hours` DECIMAL(6,2) NOT NULL DEFAULT 0,
    `basic_salary` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `total_allowances` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `overtime_pay` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `gross_salary` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `loss_of_pay_deduction` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `total_deductions` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `net_salary` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    `status` VARCHAR(30) NOT NULL DEFAULT 'draft', -- draft, pending_approval, approved, paid
    `approved_by_user_id` INT NULL,
    `approved_at` DATETIME NULL,
    `paid_at` DATETIME NULL,
    `notes` TEXT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_payroll_emp_period` (`company_id`, `employee_id`, `pay_month`, `pay_year`),
    INDEX `idx_payroll_company_period` (`company_id`, `pay_year`, `pay_month`),
    CONSTRAINT `fk_payroll_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_payroll_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_payroll_approver` FOREIGN KEY (`approved_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 18. payslips
CREATE TABLE IF NOT EXISTS `payslips` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `payroll_id` INT NOT NULL UNIQUE,
    `employee_id` INT NOT NULL,
    `payslip_number` VARCHAR(60) NOT NULL UNIQUE,
    `pay_month` INT NOT NULL,
    `pay_year` INT NOT NULL,
    `generated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `summary_json` JSON NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_payslips_company_emp` (`company_id`, `employee_id`),
    CONSTRAINT `fk_payslip_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_payslip_payroll` FOREIGN KEY (`payroll_id`) REFERENCES `payroll`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_payslip_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 19. projects
CREATE TABLE IF NOT EXISTS `projects` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `name` VARCHAR(180) NOT NULL,
    `code` VARCHAR(40) NULL,
    `description` TEXT NULL,
    `project_manager_id` INT NULL,
    `start_date` DATE NOT NULL,
    `end_date` DATE NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'planning', -- planning, active, on_hold, completed, cancelled
    `priority` VARCHAR(20) NOT NULL DEFAULT 'medium', -- low, medium, high, critical
    `progress_percent` INT NOT NULL DEFAULT 0,
    `created_by_user_id` INT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_projects_company_status` (`company_id`, `status`),
    CONSTRAINT `fk_proj_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_proj_manager` FOREIGN KEY (`project_manager_id`) REFERENCES `employees`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_proj_creator` FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 20. project_members
CREATE TABLE IF NOT EXISTS `project_members` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `project_id` INT NOT NULL,
    `employee_id` INT NOT NULL,
    `role_in_project` VARCHAR(80) NOT NULL DEFAULT 'Member',
    `assigned_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_pm_project_emp` (`project_id`, `employee_id`),
    INDEX `idx_pm_company` (`company_id`),
    CONSTRAINT `fk_pm_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_pm_project` FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_pm_emp` FOREIGN KEY (`employee_id`) REFERENCES `employees`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 21. tasks
CREATE TABLE IF NOT EXISTS `tasks` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `project_id` INT NOT NULL,
    `title` VARCHAR(200) NOT NULL,
    `description` TEXT NULL,
    `assignee_id` INT NULL,
    `created_by_user_id` INT NULL,
    `priority` VARCHAR(20) NOT NULL DEFAULT 'medium', -- low, medium, high, critical
    `status` VARCHAR(30) NOT NULL DEFAULT 'todo', -- todo, in_progress, in_review, completed
    `progress_percent` INT NOT NULL DEFAULT 0,
    `start_date` DATE NULL,
    `due_date` DATE NULL,
    `completed_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_tasks_company_status` (`company_id`, `status`),
    INDEX `idx_tasks_project` (`project_id`),
    INDEX `idx_tasks_assignee` (`assignee_id`),
    CONSTRAINT `fk_task_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_task_project` FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_task_assignee` FOREIGN KEY (`assignee_id`) REFERENCES `employees`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_task_creator` FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 22. task_comments
CREATE TABLE IF NOT EXISTS `task_comments` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `task_id` INT NOT NULL,
    `user_id` INT NOT NULL,
    `comment` TEXT NOT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_tc_task` (`task_id`),
    CONSTRAINT `fk_tc_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_tc_task` FOREIGN KEY (`task_id`) REFERENCES `tasks`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_tc_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 23. notifications
CREATE TABLE IF NOT EXISTS `notifications` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `user_id` INT NOT NULL,
    `title` VARCHAR(180) NOT NULL,
    `message` TEXT NOT NULL,
    `category` VARCHAR(40) NOT NULL DEFAULT 'general', -- invitation, leave, attendance, task, project, announcement, payroll, biometric
    `link` VARCHAR(255) NULL,
    `is_read` TINYINT(1) NOT NULL DEFAULT 0,
    `read_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_notif_company_user_read` (`company_id`, `user_id`, `is_read`),
    CONSTRAINT `fk_notif_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_notif_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 24. announcements
CREATE TABLE IF NOT EXISTS `announcements` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NOT NULL,
    `title` VARCHAR(200) NOT NULL,
    `body` TEXT NOT NULL,
    `priority` VARCHAR(20) NOT NULL DEFAULT 'normal', -- low, normal, high, urgent
    `target_role` VARCHAR(40) NULL, -- null = all roles
    `created_by_user_id` INT NULL,
    `expires_at` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_ann_company` (`company_id`),
    CONSTRAINT `fk_ann_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ann_creator` FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 25. audit_logs
CREATE TABLE IF NOT EXISTS `audit_logs` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `company_id` INT NULL,
    `user_id` INT NULL,
    `action` VARCHAR(100) NOT NULL,
    `entity_type` VARCHAR(80) NOT NULL,
    `entity_id` VARCHAR(80) NULL,
    `ip_address` VARCHAR(64) NULL,
    `details_json` JSON NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_audit_company_action` (`company_id`, `action`),
    INDEX `idx_audit_created` (`created_at`),
    CONSTRAINT `fk_audit_company` FOREIGN KEY (`company_id`) REFERENCES `companies`(`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_audit_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
