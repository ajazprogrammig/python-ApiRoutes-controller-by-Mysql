USE cmart;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `bill_counter`;
DROP TABLE IF EXISTS `sale_details`;
DROP TABLE IF EXISTS `product`;
DROP TABLE IF EXISTS `product_batch`;
DROP TABLE IF EXISTS `product_master`;
DROP TABLE IF EXISTS `sale`;
DROP TABLE IF EXISTS `scaned_qrcod`;
DROP TABLE IF EXISTS `login`;
DROP TABLE IF EXISTS `screen_access`;
DROP TABLE IF EXISTS `user_name`;
DROP TABLE IF EXISTS `usertype`;
DROP TABLE IF EXISTS `supplier`;
DROP TABLE IF EXISTS `categories`;
DROP TABLE IF EXISTS `brand`;
DROP TABLE IF EXISTS `location`;

SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE `location` (
  `location_id` BIGINT NOT NULL AUTO_INCREMENT,
  `country` VARCHAR(100) NOT NULL DEFAULT 'India',
  `state` VARCHAR(100) DEFAULT NULL,
  `district` VARCHAR(100) DEFAULT NULL,
  `city` VARCHAR(100) DEFAULT NULL,
  `pincode` VARCHAR(10) DEFAULT NULL,
  `local_area` VARCHAR(200) DEFAULT NULL,
  `district_code` VARCHAR(50) DEFAULT NULL,
  `state_code` VARCHAR(50) DEFAULT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL DEFAULT 1,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`location_id`),
  KEY `idx_loc_country` (`country`),
  KEY `idx_loc_state` (`state`),
  KEY `idx_loc_district` (`district`),
  KEY `idx_loc_city` (`city`),
  KEY `idx_loc_created_by` (`created_by`),
  KEY `idx_loc_updated_by` (`updated_by`)
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `usertype` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `user_type` VARCHAR(50) NOT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL DEFAULT 1,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_usertype_user_type` (`user_type`),
  KEY `idx_usertype_created_by` (`created_by`),
  KEY `idx_usertype_updated_by` (`updated_by`)
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `user_name` (
  `userid` BIGINT NOT NULL AUTO_INCREMENT,
  `username` VARCHAR(255) NOT NULL,
  `email_id` VARCHAR(255) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `user_type` BIGINT NOT NULL,
  `location_id` BIGINT NOT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL DEFAULT 1,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`userid`),
  UNIQUE KEY `email_id` (`email_id`),
  UNIQUE KEY `uq_user_name_username` (`username`),
  KEY `idx_user_name_user_type` (`user_type`),
  KEY `idx_user_name_location` (`location_id`),
  KEY `idx_user_name_created_by` (`created_by`),
  KEY `idx_user_name_updated_by` (`updated_by`),
  CONSTRAINT `fk_user_name_usertype` FOREIGN KEY (`user_type`) REFERENCES `usertype` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_user_name_location` FOREIGN KEY (`location_id`) REFERENCES `location` (`location_id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Seed base rows with ID = 1 so circular audit FKs can attach cleanly
INSERT INTO `location` (`location_id`, `country`, `state`, `district`, `city`, `pincode`, `local_area`, `created_by`) VALUES
(1, 'India', 'Uttar Pradesh', 'Kanpur', 'Kanpur', '110020', 'Kahukoti', 1);

INSERT INTO `usertype` (`id`, `user_type`, `created_by`) VALUES
  (1, 'Admin', 1),
  (2, 'mpos', 1),
  (3, 'Super Admin', 1);

INSERT INTO `user_name` (
  `userid`,
  `username`,
  `email_id`,
  `password_hash`,
  `created_by`,
  `is_active`,
  `is_deleted`,
  `user_type`,
  `location_id`
) VALUES (
  1,
  'ajaz_admin',
  'aj123@gmail.com',
  SHA2('1', 256),
  1,
  1,
  0,
  1,
  1
);

ALTER TABLE `location`
  ADD CONSTRAINT `fk_location_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_location_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE;

ALTER TABLE `usertype`
  ADD CONSTRAINT `fk_usertype_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_usertype_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE;

ALTER TABLE `user_name`
  ADD CONSTRAINT `fk_user_name_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_user_name_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE;

CREATE TABLE `categories` (
  `category_id` BIGINT NOT NULL AUTO_INCREMENT,
  `category_code` VARCHAR(255) DEFAULT NULL,
  `category_name` VARCHAR(255) NOT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`category_id`),
  KEY `idx_categories_created_by` (`created_by`),
  KEY `idx_categories_updated_by` (`updated_by`),
  CONSTRAINT `fk_categories_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_categories_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `brand` (
  `brand_id` BIGINT NOT NULL AUTO_INCREMENT,
  `brand_code` VARCHAR(255) DEFAULT NULL,
  `brand_name` VARCHAR(255) NOT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`brand_id`),
  KEY `idx_brand_created_by` (`created_by`),
  KEY `idx_brand_updated_by` (`updated_by`),
  CONSTRAINT `fk_brand_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_brand_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `screen_access` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `user_type` BIGINT NOT NULL,
  `screen_key` VARCHAR(100) NOT NULL,
  `screen_name` VARCHAR(150) NOT NULL,
  `screen_uri` VARCHAR(200) NOT NULL,
  `api_prefix` VARCHAR(200) DEFAULT NULL,
  `is_allowed` TINYINT(1) NOT NULL DEFAULT 1,
  `created_datetime` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `created_by` BIGINT NOT NULL DEFAULT 1,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_type_screen_key` (`user_type`, `screen_key`),
  KEY `idx_screen_access_user_type` (`user_type`),
  KEY `idx_screen_access_created_by` (`created_by`),
  KEY `idx_screen_access_updated_by` (`updated_by`),
  CONSTRAINT `fk_screen_access_usertype` FOREIGN KEY (`user_type`) REFERENCES `usertype` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_screen_access_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_screen_access_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `login` (
  `login_id` BIGINT NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT NOT NULL,
  `login_time` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `log_out_time` DATETIME(3) DEFAULT NULL,
  `session_datails` JSON NOT NULL,
  `session_token` VARCHAR(128) NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT '1',
  `device_info` VARCHAR(255) DEFAULT NULL,
  `created_by` BIGINT NOT NULL DEFAULT 1,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`login_id`),
  UNIQUE KEY `session_token` (`session_token`),
  KEY `idx_login_user_id` (`user_id`),
  KEY `idx_login_created_by` (`created_by`),
  KEY `idx_login_updated_by` (`updated_by`),
  CONSTRAINT `fk_login_user_name` FOREIGN KEY (`user_id`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_login_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_login_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `supplier` (
  `supplier_id` BIGINT NOT NULL AUTO_INCREMENT,
  `supplier_name` VARCHAR(200) NOT NULL,
  `supplier_code` VARCHAR(50) DEFAULT NULL,
  `contact_person` VARCHAR(150) DEFAULT NULL,
  `mobile` VARCHAR(20) DEFAULT NULL,
  `email` VARCHAR(150) DEFAULT NULL,
  `location_id` BIGINT NOT NULL,
  `is_active` INT DEFAULT 1,
  `is_deleted` INT DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`supplier_id`),
  UNIQUE KEY `supplier_code` (`supplier_code`),
  KEY `idx_supplier_location_id` (`location_id`),
  KEY `idx_supplier_created_by` (`created_by`),
  KEY `idx_supplier_updated_by` (`updated_by`),
  CONSTRAINT `fk_supplier_location` FOREIGN KEY (`location_id`) REFERENCES `location` (`location_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_supplier_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_supplier_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `product_master` (
  `product_id` BIGINT NOT NULL AUTO_INCREMENT,
  `product_name` VARCHAR(255) NOT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`product_id`),
  UNIQUE KEY `uk_product_master_product_name` (`product_name`),
  KEY `idx_pm_created_by` (`created_by`),
  KEY `idx_pm_updated_by` (`updated_by`),
  CONSTRAINT `fk_pm_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_pm_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `product_batch` (
  `batch_id` VARCHAR(50) NOT NULL,
  `product_id` BIGINT NOT NULL,
  `supplier_id` BIGINT DEFAULT NULL,
  `supplier_name` VARCHAR(200) DEFAULT NULL,
  `supplier_batch_no` VARCHAR(100) DEFAULT NULL,
  `purchase_date` DATE DEFAULT NULL,
  `manufacturing_date` DATE DEFAULT NULL,
  `expiry_date` DATE DEFAULT NULL,
  `purchase_price` DECIMAL(12,2) NOT NULL DEFAULT '0.00',
  `mrp` DECIMAL(12,2) DEFAULT '0.00',
  `selling_price` DECIMAL(12,2) DEFAULT '0.00',
  `quantity_received` DECIMAL(12,3) NOT NULL DEFAULT '0.000',
  `quantity_available` DECIMAL(12,3) NOT NULL DEFAULT '0.000',
  `quantity_damaged` DECIMAL(12,3) NOT NULL DEFAULT '0.000',
  `invoice_no` VARCHAR(100) DEFAULT NULL,
  `batch_status` ENUM('ACTIVE','EXPIRED','HOLD','EMPTY') DEFAULT 'ACTIVE',
  `remarks` VARCHAR(500) DEFAULT NULL,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`batch_id`),
  KEY `idx_batch_product` (`product_id`),
  KEY `idx_batch_expiry` (`expiry_date`),
  KEY `idx_batch_status` (`batch_status`),
  KEY `idx_batch_supplier` (`supplier_id`),
  KEY `idx_batch_created_by` (`created_by`),
  KEY `idx_batch_updated_by` (`updated_by`),
  CONSTRAINT `fk_product_batch_product` FOREIGN KEY (`product_id`) REFERENCES `product_master` (`product_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_batch_supplier` FOREIGN KEY (`supplier_id`) REFERENCES `supplier` (`supplier_id`) ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT `fk_product_batch_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_batch_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `product` (
  `product_id` BIGINT NOT NULL,
  `batch_id` VARCHAR(50) NOT NULL,
  `created_datetime` DATETIME(6) DEFAULT NULL,
  `product_name` VARCHAR(255) NOT NULL,
  `qr_code` VARCHAR(255) NOT NULL,
  `qr_image` LONGBLOB NOT NULL,
  `update_by` VARCHAR(255) DEFAULT NULL,
  `updated_datetime` DATETIME(6) DEFAULT NULL,
  `nop` INT DEFAULT 1,
  `purchase_amount` DECIMAL(38,2) DEFAULT 0.00,
  `profit_percent` DECIMAL(38,2) DEFAULT 0.00,
  `mrp` DECIMAL(38,2) DEFAULT 0.00,
  `discount_percent` DECIMAL(38,2) DEFAULT 0.00,
  `sale_amount` DECIMAL(38,2) DEFAULT 0.00,
  `discount_percent_on_batch` DECIMAL(38,2) DEFAULT 0.00,
  `batch_amount` DECIMAL(38,2) DEFAULT 0.00,
  `category_id` BIGINT NOT NULL,
  `brand_id` BIGINT NOT NULL,
  `description` TEXT,
  `is_active` INT NOT NULL DEFAULT 1,
  `is_deleted` INT NOT NULL DEFAULT 0,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  UNIQUE KEY `UKobbw7tyhyrsbdoo8sltertan6` (`qr_code`),
  KEY `idx_product_category_id` (`category_id`),
  KEY `idx_product_brand_id` (`brand_id`),
  KEY `idx_product_created_by` (`created_by`),
  KEY `idx_product_updated_by` (`updated_by`),
  CONSTRAINT `fk_product_id` FOREIGN KEY (`product_id`) REFERENCES `product_master` (`product_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_batch_id` FOREIGN KEY (`batch_id`) REFERENCES `product_batch` (`batch_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_category` FOREIGN KEY (`category_id`) REFERENCES `categories` (`category_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_brand` FOREIGN KEY (`brand_id`) REFERENCES `brand` (`brand_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_product_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `sale` (
  `bill_number` BIGINT NOT NULL,
  `bill_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `total_amount` DECIMAL(12,2) NOT NULL,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`bill_number`),
  KEY `idx_sale_created_by` (`created_by`),
  KEY `idx_sale_updated_by` (`updated_by`),
  CONSTRAINT `fk_sale_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_sale_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `sale_details` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `bill_number` BIGINT NOT NULL,
  `product_id` BIGINT NOT NULL,
  `batch_id` VARCHAR(50) DEFAULT NULL,
  `qr_code` VARCHAR(255) DEFAULT NULL,
  `sale_mode` ENUM('ITEM','BATCH') NOT NULL DEFAULT 'ITEM',
  `product_name` VARCHAR(255) NOT NULL,
  `mrp` DECIMAL(12,2) NOT NULL,
  `sale_price` DECIMAL(12,2) NOT NULL,
  `purchase_price` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  `quantity` INT NOT NULL,
  `line_total` DECIMAL(12,2) NOT NULL,
  `profit_loss` DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_sale_details_sale` (`bill_number`),
  KEY `fk_sale_details_product` (`product_id`),
  KEY `idx_sale_details_batch` (`batch_id`),
  KEY `idx_sale_details_qr` (`qr_code`),
  KEY `idx_sale_details_created_by` (`created_by`),
  KEY `idx_sale_details_updated_by` (`updated_by`),
  CONSTRAINT `fk_sale_details_product` FOREIGN KEY (`product_id`) REFERENCES `product_master` (`product_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_sale_details_sale` FOREIGN KEY (`bill_number`) REFERENCES `sale` (`bill_number`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_sale_details_batch` FOREIGN KEY (`batch_id`) REFERENCES `product_batch` (`batch_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_sale_details_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_sale_details_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `bill_counter` (
  `id` INT NOT NULL,
  `last_bill_number` BIGINT NOT NULL,
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_bill_counter_created_by` (`created_by`),
  KEY `idx_bill_counter_updated_by` (`updated_by`),
  CONSTRAINT `fk_bill_counter_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_bill_counter_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `scaned_qrcod` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `q_rcode` VARCHAR(255) NOT NULL,
  `date_time` BIGINT NOT NULL,
  `status` INT NOT NULL DEFAULT '0',
  `userid` BIGINT NOT NULL DEFAULT '1',
  `created_by` BIGINT NOT NULL,
  `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `updated_by` BIGINT DEFAULT NULL,
  `updated_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_scaned_qrcod_qr` (`q_rcode`),
  KEY `idx_scaned_qrcod_status_user` (`status`, `userid`),
  KEY `idx_scaned_qrcod_created_by` (`created_by`),
  KEY `idx_scaned_qrcod_updated_by` (`updated_by`),
  CONSTRAINT `fk_scaned_qrcod_userid` FOREIGN KEY (`userid`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_scaned_qrcod_created_by` FOREIGN KEY (`created_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_scaned_qrcod_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `user_name` (`userid`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=INNODB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
