/*M!999999\- enable the sandbox mode */ 
-- MariaDB dump 10.19  Distrib 10.11.14-MariaDB, for debian-linux-gnu (x86_64)
--
-- Host: localhost    Database: feishu_card
-- ------------------------------------------------------
-- Server version	10.11.14-MariaDB-0+deb12u2

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `cards`
--

DROP TABLE IF EXISTS `cards`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `cards` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `msg_id` varchar(64) DEFAULT NULL COMMENT '飞书消息ID',
  `receive_open_id` varchar(64) NOT NULL COMMENT '接收者OpenID',
  `receive_name` varchar(128) DEFAULT NULL COMMENT '接收者名称',
  `card_type` varchar(32) DEFAULT NULL COMMENT '卡片类型',
  `card_title` varchar(256) DEFAULT NULL COMMENT '卡片标题',
  `card_content` text DEFAULT NULL COMMENT '卡片内容',
  `buttons` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT '按钮列表' CHECK (json_valid(`buttons`)),
  `click_record` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT '点击记录' CHECK (json_valid(`click_record`)),
  `send_time` datetime DEFAULT current_timestamp(),
  `click_time` datetime DEFAULT NULL COMMENT '点击时间',
  `status` tinyint(4) DEFAULT 1 COMMENT '状态: 0未点击 1已点击',
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_receive_open_id` (`receive_open_id`),
  KEY `idx_msg_id` (`msg_id`),
  KEY `idx_status` (`status`)
) ENGINE=InnoDB AUTO_INCREMENT=14 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='卡片记录表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `group_members`
--

DROP TABLE IF EXISTS `group_members`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `group_members` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `chat_id` varchar(64) NOT NULL COMMENT '群ID',
  `user_id` varchar(64) DEFAULT NULL COMMENT 'UserID',
  `open_id` varchar(64) DEFAULT NULL COMMENT 'OpenID',
  `union_id` varchar(64) DEFAULT NULL COMMENT 'UnionID',
  `name` varchar(128) DEFAULT NULL COMMENT '姓名',
  `english_name` varchar(128) DEFAULT NULL COMMENT '英文名',
  `avatar_url` varchar(512) DEFAULT NULL COMMENT '头像URL',
  `email` varchar(128) DEFAULT NULL COMMENT '邮箱',
  `mobile` varchar(32) DEFAULT NULL COMMENT '手机号',
  `role` varchar(32) DEFAULT NULL COMMENT '角色: owner/admin/member',
  `join_time` datetime DEFAULT NULL COMMENT '入群时间',
  `last_sync_time` datetime DEFAULT current_timestamp(),
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_chat_open` (`chat_id`,`open_id`),
  KEY `idx_chat_id` (`chat_id`),
  KEY `idx_open_id` (`open_id`),
  KEY `idx_role` (`role`)
) ENGINE=InnoDB AUTO_INCREMENT=148 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='群成员信息表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `groups`
--

DROP TABLE IF EXISTS `groups`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `groups` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `chat_id` varchar(64) NOT NULL COMMENT '群ID',
  `name` varchar(256) DEFAULT NULL COMMENT '群名称',
  `avatar` varchar(512) DEFAULT NULL COMMENT '群头像',
  `description` text DEFAULT NULL COMMENT '群描述',
  `owner_id_type` varchar(32) DEFAULT NULL COMMENT '群主ID类型',
  `owner_id` varchar(64) DEFAULT NULL COMMENT '群主ID',
  `owner_id_type_v2` varchar(32) DEFAULT NULL COMMENT '群主ID类型(v2)',
  `owner_open_id` varchar(64) DEFAULT NULL COMMENT '群主OpenID',
  `owner_user_id` varchar(64) DEFAULT NULL COMMENT '群主UserID',
  `external` tinyint(4) DEFAULT 0 COMMENT '是否外部群',
  `status` tinyint(4) DEFAULT 1 COMMENT '状态: 0已解散 1正常',
  `member_count` int(11) DEFAULT 0 COMMENT '成员数量',
  `admin_ids` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT '管理员ID列表' CHECK (json_valid(`admin_ids`)),
  `bot_ids` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT '机器人ID列表' CHECK (json_valid(`bot_ids`)),
  `last_sync_time` datetime DEFAULT current_timestamp(),
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `chat_id` (`chat_id`),
  KEY `idx_chat_id` (`chat_id`),
  KEY `idx_owner_id` (`owner_id`),
  KEY `idx_status` (`status`)
) ENGINE=InnoDB AUTO_INCREMENT=20 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='群列表表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `task_completions`
--

DROP TABLE IF EXISTS `task_completions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `task_completions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `task_id` int(11) NOT NULL,
  `user_id` varchar(64) NOT NULL,
  `user_name` varchar(255) DEFAULT '',
  `completed_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_task_user` (`task_id`,`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `task_reviews`
--

DROP TABLE IF EXISTS `task_reviews`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `task_reviews` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `task_id` int(11) NOT NULL COMMENT '任务ID',
  `reviewer_id` varchar(64) DEFAULT NULL COMMENT '审核人ID',
  `reviewer_name` varchar(50) DEFAULT NULL COMMENT '审核人名字',
  `action` tinyint(4) DEFAULT NULL COMMENT '1通过 2驳回',
  `remark` varchar(200) DEFAULT NULL COMMENT '审核备注',
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_task` (`task_id`)
) ENGINE=InnoDB AUTO_INCREMENT=26 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `tasks`
--

DROP TABLE IF EXISTS `tasks`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `tasks` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `task_no` varchar(32) DEFAULT NULL COMMENT '任务编号',
  `title` varchar(100) NOT NULL COMMENT '任务标题',
  `task_type` varchar(20) DEFAULT NULL COMMENT '任务类型',
  `description` text DEFAULT NULL COMMENT '任务描述',
  `priority` tinyint(4) DEFAULT 3 COMMENT '优先级：1紧急 2高 3普通 4低',
  `status` tinyint(4) DEFAULT 1 COMMENT '状态：1待执行 2进行中 3已完成 4已取消',
  `assignee_id` varchar(255) DEFAULT NULL,
  `assignee_name` varchar(255) DEFAULT NULL,
  `reviewer_id` varchar(255) DEFAULT NULL,
  `reviewer_name` varchar(255) DEFAULT NULL,
  `review_status` tinyint(4) DEFAULT 0 COMMENT '审核状态：0待审核 1通过 2驳回',
  `review_remark` varchar(200) DEFAULT NULL COMMENT '审核备注',
  `due_date` date DEFAULT NULL COMMENT '截止日期',
  `due_time` time DEFAULT NULL COMMENT '截止时间',
  `completed_at` datetime DEFAULT NULL COMMENT '完成时间',
  `reviewed_at` datetime DEFAULT NULL COMMENT '审核时间',
  `remind_at` datetime DEFAULT NULL COMMENT '提醒时间',
  `attachment_urls` text DEFAULT NULL COMMENT '附件图片JSON',
  `remark` text DEFAULT NULL COMMENT '备注',
  `created_by` varchar(64) DEFAULT NULL,
  `created_by_name` varchar(50) DEFAULT NULL COMMENT '创建人名字',
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `repeat_type` varchar(20) DEFAULT NULL COMMENT '循环类型：daily每周/月/年',
  `repeat_interval` int(11) DEFAULT 1 COMMENT '循环间隔',
  `repeat_end_date` date DEFAULT NULL COMMENT '循环结束日期',
  `parent_task_id` int(11) DEFAULT NULL COMMENT '父任务ID（循环任务）',
  `last_remind_at` datetime DEFAULT NULL COMMENT '最后提醒时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `task_no` (`task_no`),
  KEY `idx_assignee` (`assignee_id`),
  KEY `idx_status` (`status`),
  KEY `idx_due_date` (`due_date`),
  KEY `idx_remind` (`remind_at`)
) ENGINE=InnoDB AUTO_INCREMENT=30 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `open_id` varchar(64) NOT NULL COMMENT '飞书OpenID',
  `union_id` varchar(64) DEFAULT NULL COMMENT '飞书UnionID',
  `name` varchar(128) DEFAULT NULL COMMENT '用户名称',
  `avatar_url` varchar(512) DEFAULT NULL COMMENT '头像URL',
  `email` varchar(128) DEFAULT NULL COMMENT '邮箱',
  `mobile` varchar(32) DEFAULT NULL COMMENT '手机号',
  `status` tinyint(4) DEFAULT 1 COMMENT '状态: 0禁用 1正常',
  `last_login_time` datetime DEFAULT NULL COMMENT '最后登录时间',
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `admin` tinyint(1) DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `open_id` (`open_id`),
  KEY `idx_open_id` (`open_id`),
  KEY `idx_status` (`status`)
) ENGINE=InnoDB AUTO_INCREMENT=14 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='用户表';
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-04-02 15:26:46
