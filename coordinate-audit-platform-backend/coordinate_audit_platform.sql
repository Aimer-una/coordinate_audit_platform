/*
 Navicat Premium Data Transfer

 Source Server         : Elysia
 Source Server Type    : MySQL
 Source Server Version : 80031
 Source Host           : localhost:3306
 Source Schema         : coordinate_audit_platform

 Target Server Type    : MySQL
 Target Server Version : 80031
 File Encoding         : 65001

 Date: 19/12/2026 11:18:24
*/

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for apply_file_version
-- ----------------------------
DROP TABLE IF EXISTS `apply_file_version`;
CREATE TABLE `apply_file_version`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `team_id` bigint(0) NOT NULL COMMENT '申报团队id',
  `version_no` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '版本号 v1/v2',
  `upload_user_id` bigint(0) NOT NULL COMMENT '上传人id',
  `remark` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '版本修改备注',
  `is_latest` tinyint(0) NULL DEFAULT 1 COMMENT '是否最新版本 1是 0否',
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT 'archived' COMMENT '版本状态：active 当前编辑中 / archived 已封存（文件保留可追溯）',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 77 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '申报材料版本表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for apply_team
-- ----------------------------
DROP TABLE IF EXISTS `apply_team`;
CREATE TABLE `apply_team`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `comp_id` bigint(0) NULL DEFAULT NULL COMMENT '所属竞赛id，可空（未关联比赛时为空）',
  `team_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '项目/团队名称',
  `project_intro` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '项目简介摘要',
  `leader_user_id` bigint(0) NOT NULL COMMENT '队长学生id',
  `teacher_user_id` bigint(0) NULL DEFAULT NULL COMMENT '指导老师id，可为空',
  `apply_status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT 'draft' COMMENT '状态：draft/submitted/teacher_pass/teacher_reject/review_finish',
  `final_score` decimal(6, 2) NULL DEFAULT NULL COMMENT '最终加权总分',
  `rank_num` int(0) NULL DEFAULT NULL COMMENT '名次',
  `reject_reason` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '导师驳回理由',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9108 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '申报团队项目表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for attachment
-- ----------------------------
DROP TABLE IF EXISTS `attachment`;
CREATE TABLE `attachment`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `version_id` bigint(0) NOT NULL COMMENT '关联版本id',
  `file_name` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '原始文件名',
  `file_path` varchar(300) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '服务器存储路径',
  `file_type` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '文件类型 pdf/image/docx',
  `file_size` bigint(0) NULL DEFAULT NULL COMMENT '文件大小(字节)',
  `tag` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '标签：申报书/佐证材料',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 106 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '附件文件表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for competition
-- ----------------------------
DROP TABLE IF EXISTS `competition`;
CREATE TABLE `competition`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `comp_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '竞赛名称',
  `comp_type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '竞赛类型：学科竞赛/大创项目/课程竞赛',
  `comp_desc` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '竞赛简介、申报要求',
  `max_members` int(0) NOT NULL DEFAULT 5 COMMENT '每队最多队友数（不含队长）',
  `max_teachers` int(0) NOT NULL DEFAULT 1 COMMENT '每队最多指导老师数',
  `start_time` datetime(0) NULL DEFAULT NULL COMMENT '申报开始时间',
  `end_time` datetime(0) NULL DEFAULT NULL COMMENT '申报截止时间',
  `review_start` datetime(0) NULL DEFAULT NULL COMMENT '评审开始时间',
  `review_end` datetime(0) NULL DEFAULT NULL COMMENT '评审截止时间',
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT 'draft' COMMENT '状态：draft/open/reviewing/finished/closed（管理员只能操作draft open closed状态，其余状态根据时间算出来但是不入库）',
  `create_user_id` bigint(0) NOT NULL COMMENT '创建管理员id',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9006 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '竞赛信息表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for competition_judge
-- ----------------------------
DROP TABLE IF EXISTS `competition_judge`;
CREATE TABLE `competition_judge`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `comp_id` bigint(0) NOT NULL COMMENT '竞赛id',
  `judge_user_id` bigint(0) NOT NULL COMMENT '评委的用户id（角色仍是 teacher）',
  `create_user_id` bigint(0) NOT NULL COMMENT '指定的管理员id',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_comp_judge`(`comp_id`, `judge_user_id`) USING BTREE,
  INDEX `idx_judge_user`(`judge_user_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9007 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '比赛评委表（按比赛指定，老师角色不变）' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for review_criterion
-- ----------------------------
DROP TABLE IF EXISTS `review_criterion`;
CREATE TABLE `review_criterion`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `comp_id` bigint(0) NOT NULL COMMENT '关联竞赛id',
  `criterion_name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '打分指标名称',
  `criterion_desc` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '指标说明',
  `score_max` decimal(5, 2) NOT NULL COMMENT '该项满分',
  `sort` int(0) NULL DEFAULT 0 COMMENT '排序号',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9009 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '评审打分指标表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for review_score
-- ----------------------------
DROP TABLE IF EXISTS `review_score`;
CREATE TABLE `review_score`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `team_id` bigint(0) NOT NULL COMMENT '项目id',
  `judge_user_id` bigint(0) NOT NULL COMMENT '打分的评委用户id',
  `criterion_id` bigint(0) NOT NULL COMMENT '评分指标id',
  `score` decimal(5, 2) NOT NULL COMMENT '单项分数',
  `comment` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '评委评语',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '打分提交时间',
  `update_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '修改时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_score`(`team_id`, `judge_user_id`, `criterion_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 22 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '评审打分记录表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sys_email_code
-- ----------------------------
DROP TABLE IF EXISTS `sys_email_code`;
CREATE TABLE `sys_email_code`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '学号/工号，一人一行，重发即覆盖',
  `code_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '验证码哈希',
  `expire_time` datetime(0) NOT NULL COMMENT '过期时间',
  `attempts` int(0) NOT NULL DEFAULT 0 COMMENT '错误尝试次数',
  `last_sent_time` datetime(0) NOT NULL COMMENT '最近一次发送时间',
  `create_time` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_username`(`username`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 4 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '邮箱验证码表（忘记密码）' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sys_message
-- ----------------------------
DROP TABLE IF EXISTS `sys_message`;
CREATE TABLE `sys_message`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `receiver_user_id` bigint(0) NOT NULL COMMENT '接收人用户id',
  `sender_user_id` bigint(0) NULL DEFAULT NULL COMMENT '发送人用户id（邀请入队时是队长）',
  `msg_type` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'team_invite' COMMENT '消息类型：team_invite 邀请入队 \"team_left\" 退出队伍, \"team_kicked\"踢出退伍',
  `content` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '消息正文（邀请类消息不存文字，展示时按队伍信息现拼）',
  `team_id` bigint(0) NULL DEFAULT NULL COMMENT '关联的队伍id',
  `invite_role` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '邀请加入的身份 member队友 / teacher指导老师',
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'pending' COMMENT 'pending 待确认 / accepted 已同意 / rejected 已拒绝 / left 已退出 / kicked 已移出；',
  `reject_reason` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '拒绝理由（选填）',
  `is_read` tinyint(0) NULL DEFAULT 0 COMMENT '是否已读 0未读 1已读',
  `handle_time` datetime(0) NULL DEFAULT NULL COMMENT '同意/拒绝/撤回的时间',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `idx_receiver`(`receiver_user_id`) USING BTREE,
  INDEX `idx_team`(`team_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 27 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '站内消息表（邀请入队等通知）' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sys_roster
-- ----------------------------
DROP TABLE IF EXISTS `sys_roster`;
CREATE TABLE `sys_roster`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `user_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '学号/工号',
  `user_type` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '用户类型：student/teacher',
  `real_name` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '真实姓名，注册时核对用',
  `academy` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '学院，注册时带到账号里',
  `grade_year` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '届，如 2026（教师为空）',
  `class_name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '班级（教师为空）',
  `activate_code` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '激活码哈希（pwdlib 处理，不存明文）',
  `activate_expire_time` datetime(0) NULL DEFAULT NULL COMMENT '激活码过期时间，建议 24 小时',
  `is_activated` tinyint(0) NOT NULL DEFAULT 0 COMMENT '是否已激活注册：0-否，1-是',
  `is_deleted` tinyint(1) NOT NULL DEFAULT 0 COMMENT '是否删除：0-否，1-是',
  `create_time` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_user_no`(`user_no`) USING BTREE,
  INDEX `idx_user_type`(`user_type`) USING BTREE,
  INDEX `idx_academy`(`academy`) USING BTREE,
  INDEX `idx_activate_expire_time`(`activate_expire_time`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 171 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '校内人员名单表（学生/教师账号）' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sys_user
-- ----------------------------
DROP TABLE IF EXISTS `sys_user`;
CREATE TABLE `sys_user`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '登录账号(学号/工号)',
  `password` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '加密密码',
  `real_name` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '真实姓名',
  `phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '联系电话',
  `email` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '邮箱',
  `role` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '角色：student/teacher/judge/admin',
  `academy` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '学院',
  `grade_year` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '届，如 2026（冗余自名单，教师为空）',
  `class_name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '班级（冗余自名单，教师为空）',
  `status` tinyint(0) NULL DEFAULT 1 COMMENT '状态 0禁用 1正常',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除 0未删 1已删',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0) COMMENT '更新时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `username`(`username`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9017 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '系统用户表' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for team_member
-- ----------------------------
DROP TABLE IF EXISTS `team_member`;
CREATE TABLE `team_member`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT COMMENT '主键',
  `team_id` bigint(0) NOT NULL COMMENT '申报团队id',
  `user_id` bigint(0) NOT NULL COMMENT '学生用户id',
  `member_role` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '身份 leader队长 / member队员',
  `student_id` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '学号',
  `is_deleted` tinyint(0) NULL DEFAULT 0 COMMENT '逻辑删除',
  `create_time` datetime(0) NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 9147 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '团队成员表' ROW_FORMAT = Dynamic;

SET FOREIGN_KEY_CHECKS = 1;
