/*
 大学生竞赛协作与评审平台 —— 演示数据

 用法：先执行 coordinate_audit_platform.sql 建表，再【启动一次后端】（自动创建管理员 admin），
      然后执行本文件。可以重复执行：
      每次先删掉上一次插入的演示数据（按 id 段清理），再重新插入。
      只动演示数据自己的 id 段，不影响库里其他数据。

 账号（密码统一 123456）：
      demo_tea01 ~ demo_tea03   评委（王海 / 李静 / 张伟）
      demo_tea04                指导老师（陈岚，只带队伍不当评委）
      demo_stu01 ~ demo_stu12   学生
      管理员用系统自带的 admin（不是本脚本创建的）

 比赛（时间都相对“执行当下”，所以什么时候执行阶段都是对的）：
 id 段清理），再重新插入。
      只动演示数据自己的 id 段，不影响库里其他数据。

 账号（密码统一 123456）：
      demo_tea01 ~ demo_tea03   评委（王海 / 李静 / 张伟）
      demo_tea04                指导老师（陈岚，只带队伍不当评委）
      demo_stu01 ~ demo_stu12   学生
      管理员用系统自带的 admin（不是本脚本创建的）

 比赛（时间都相对“执行当下”，所以什么时候执行阶段都是对的）：
      9001001 智慧校园创新设计大赛    评审中   已有部分评分，可演示打分、修改评分、实时排名
      9001002 大学生程序设计竞赛      报名中   各申报状态的队伍都有，还有一条待处理的入队邀请
      9001003 人工智能应用挑战赛      待评审   队伍都已通过审核但没人打分，可演示改评委和评分指标
      9001004 全国大学生数学建模竞赛  已结束   全部评完，有并列名次，可演示查看排名和导出 Excel
      9001005 创新创业训练营          未开始
      9001006 「互联网+」创新创业大赛  草稿     只有管理员能看到（未发布）

 id 段（都在 900 万以上，正常使用的库到不了这里；重复执行时只清理这些号段）：
      名单/用户 9001xxx，比赛 9002xxx，队伍 9003xxx，成员 9004xxx，消息 9005xxx，
      评委 9006xxx，指标 9007xxx，评分 9008xxx
*/

SET NAMES utf8mb4;

-- 比赛的创建人：库里第一个管理员。库里没有管理员时给出明确提示
-- （管理员是后端第一次启动时自动创建的，见 .env 的 BOOTSTRAP_ADMIN_*）
SET @admin_id = (SELECT MIN(`id`) FROM `sys_user` WHERE `role` = 'admin');
DROP PROCEDURE IF EXISTS `demo_seed_check_admin`;
DELIMITER $$
CREATE PROCEDURE `demo_seed_check_admin`()
BEGIN
  IF @admin_id IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '库里没有管理员账号：请先启动一次后端（会自动创建 admin），再执行本脚本';
  END IF;
END$$
DELIMITER ;
CALL `demo_seed_check_admin`();
DROP PROCEDURE `demo_seed_check_admin`;

-- ---------- 0. 清理上一次的演示数据 ----------
DELETE FROM `review_score`       WHERE `id` BETWEEN 9008001 AND 9008999;
DELETE FROM `review_criterion`   WHERE `id` BETWEEN 9007001 AND 9007999;
DELETE FROM `competition_judge`  WHERE `id` BETWEEN 9006001 AND 9006999;
DELETE FROM `sys_message`        WHERE `id` BETWEEN 9005001 AND 9005999;
DELETE FROM `team_member`        WHERE `id` BETWEEN 9004001 AND 9004999;
DELETE FROM `apply_team`         WHERE `id` BETWEEN 9003001 AND 9003999;
DELETE FROM `competition`        WHERE `id` BETWEEN 9002001 AND 9002999;
DELETE FROM `sys_user`           WHERE `id` BETWEEN 9001001 AND 9001999 AND `username` LIKE 'demo\_%';
DELETE FROM `sys_roster`         WHERE `id` BETWEEN 9001001 AND 9001999 AND `user_no`   LIKE 'demo\_%';

-- 所有演示账号的密码都是 123456（argon2 哈希）
SET @pwd = '$argon2id$v=19$m=65536,t=3,p=4$LSEdCsPDDuxrE3VejQx5ew$kaZVTVOCsnw2DbQ4ZcwYVt056D4o+W+QSXRjC3dyGX4';

-- ---------- 1. 校内人员名单（都已激活注册） ----------
INSERT INTO `sys_roster` (`id`, `user_no`, `user_type`, `real_name`, `academy`, `grade_year`, `class_name`, `is_activated`) VALUES
(9001001, 'demo_tea01', 'teacher', '王海', '计算机学院',   NULL, NULL, 1),
(9001002, 'demo_tea02', 'teacher', '李静', '计算机学院',   NULL, NULL, 1),
(9001003, 'demo_tea03', 'teacher', '张伟', '软件学院',     NULL, NULL, 1),
(9001004, 'demo_tea04', 'teacher', '陈岚', '软件学院',     NULL, NULL, 1),
(9001005, 'demo_stu01', 'student', '林晓阳', '计算机学院', '2024', '计科2401', 1),
(9001006, 'demo_stu02', 'student', '周子墨', '计算机学院', '2024', '计科2401', 1),
(9001007, 'demo_stu03', 'student', '黄诗涵', '计算机学院', '2024', '计科2402', 1),
(9001008, 'demo_stu04', 'student', '吴俊杰', '计算机学院', '2024', '计科2402', 1),
(9001009, 'demo_stu05', 'student', '郑雨桐', '软件学院',   '2024', '软工2401', 1),
(9001010, 'demo_stu06', 'student', '冯浩然', '软件学院',   '2024', '软工2401', 1),
(9001011, 'demo_stu07', 'student', '何欣怡', '软件学院',   '2024', '软工2402', 1),
(9001012, 'demo_stu08', 'student', '许天佑', '软件学院',   '2024', '软工2402', 1),
(9001013, 'demo_stu09', 'student', '沈佳琪', '计算机学院', '2023', '计科2301', 1),
(9001014, 'demo_stu10', 'student', '曹泽宇', '计算机学院', '2023', '计科2301', 1),
(9001015, 'demo_stu11', 'student', '唐婉清', '软件学院',   '2023', '软工2301', 1),
(9001016, 'demo_stu12', 'student', '袁启航', '软件学院',   '2023', '软工2301', 1),
-- 下面两名还没激活：用来演示「生成激活码 → 注册」
(9001017, 'demo_new01', 'student', '杜若曦', '计算机学院', '2025', '计科2501', 0),
(9001018, 'demo_new02', 'student', '叶承泽', '软件学院',   '2025', '软工2501', 0);

-- ---------- 2. 用户账号 ----------
INSERT INTO `sys_user` (`id`, `username`, `password`, `real_name`, `email`, `role`, `academy`, `grade_year`, `class_name`) VALUES
(9001001, 'demo_tea01', @pwd, '王海',   'demo_tea01@example.com', 'teacher', '计算机学院', NULL, NULL),
(9001002, 'demo_tea02', @pwd, '李静',   'demo_tea02@example.com', 'teacher', '计算机学院', NULL, NULL),
(9001003, 'demo_tea03', @pwd, '张伟',   'demo_tea03@example.com', 'teacher', '软件学院',   NULL, NULL),
(9001004, 'demo_tea04', @pwd, '陈岚',   'demo_tea04@example.com', 'teacher', '软件学院',   NULL, NULL),
(9001005, 'demo_stu01', @pwd, '林晓阳', 'demo_stu01@example.com', 'student', '计算机学院', '2024', '计科2401'),
(9001006, 'demo_stu02', @pwd, '周子墨', 'demo_stu02@example.com', 'student', '计算机学院', '2024', '计科2401'),
(9001007, 'demo_stu03', @pwd, '黄诗涵', 'demo_stu03@example.com', 'student', '计算机学院', '2024', '计科2402'),
(9001008, 'demo_stu04', @pwd, '吴俊杰', 'demo_stu04@example.com', 'student', '计算机学院', '2024', '计科2402'),
(9001009, 'demo_stu05', @pwd, '郑雨桐', 'demo_stu05@example.com', 'student', '软件学院',   '2024', '软工2401'),
(9001010, 'demo_stu06', @pwd, '冯浩然', 'demo_stu06@example.com', 'student', '软件学院',   '2024', '软工2401'),
(9001011, 'demo_stu07', @pwd, '何欣怡', 'demo_stu07@example.com', 'student', '软件学院',   '2024', '软工2402'),
(9001012, 'demo_stu08', @pwd, '许天佑', 'demo_stu08@example.com', 'student', '软件学院',   '2024', '软工2402'),
(9001013, 'demo_stu09', @pwd, '沈佳琪', 'demo_stu09@example.com', 'student', '计算机学院', '2023', '计科2301'),
(9001014, 'demo_stu10', @pwd, '曹泽宇', 'demo_stu10@example.com', 'student', '计算机学院', '2023', '计科2301'),
(9001015, 'demo_stu11', @pwd, '唐婉清', 'demo_stu11@example.com', 'student', '软件学院',   '2023', '软工2301'),
(9001016, 'demo_stu12', @pwd, '袁启航', 'demo_stu12@example.com', 'student', '软件学院',   '2023', '软工2301');

-- ---------- 3. 比赛 ----------
INSERT INTO `competition`
  (`id`, `comp_name`, `comp_type`, `comp_desc`, `max_members`, `max_teachers`,
   `start_time`, `end_time`, `review_start`, `review_end`, `status`, `create_user_id`, `create_time`) VALUES
-- 评审中：申报已截止 3 天，评审开始 1 天，还有 5 天截止
(9002001, '智慧校园创新设计大赛', '学科竞赛',
 '围绕智慧校园主题，提出并实现一个解决校园实际问题的软件或硬件方案。每队 1~5 人，需提交申报书及相关佐证材料。',
 4, 1, NOW() - INTERVAL 20 DAY, NOW() - INTERVAL 3 DAY, NOW() - INTERVAL 1 DAY, NOW() + INTERVAL 5 DAY, 'open', @admin_id, NOW() - INTERVAL 25 DAY),
-- 报名中：5 天前开始，10 天后截止
(9002002, '大学生程序设计竞赛', '课程竞赛',
 '以小组为单位完成一个完整的程序设计作品，考察算法设计、编码实现与团队协作能力。',
 4, 1, NOW() - INTERVAL 5 DAY, NOW() + INTERVAL 10 DAY, NOW() + INTERVAL 11 DAY, NOW() + INTERVAL 18 DAY, 'open', @admin_id, NOW() - INTERVAL 8 DAY),
-- 待评审：昨天申报截止，评审后天开始
(9002003, '人工智能应用挑战赛', '学科竞赛',
 '运用机器学习、大模型等技术解决真实场景问题，提交技术方案与演示。',
 4, 2, NOW() - INTERVAL 15 DAY, NOW() - INTERVAL 1 DAY, NOW() + INTERVAL 2 DAY, NOW() + INTERVAL 9 DAY, 'open', @admin_id, NOW() - INTERVAL 18 DAY),
-- 已结束：评审 3 天前截止
(9002004, '全国大学生数学建模竞赛', '学科竞赛',
 '根据赛题在规定时间内完成模型建立、求解与论文撰写。',
 3, 1, NOW() - INTERVAL 40 DAY, NOW() - INTERVAL 20 DAY, NOW() - INTERVAL 18 DAY, NOW() - INTERVAL 3 DAY, 'open', @admin_id, NOW() - INTERVAL 45 DAY),
-- 未开始：7 天后开始报名
(9002005, '创新创业训练营', '大创项目',
 '面向有创业想法的学生团队，提供导师辅导与项目孵化支持。',
 5, 2, NOW() + INTERVAL 7 DAY, NOW() + INTERVAL 30 DAY, NOW() + INTERVAL 32 DAY, NOW() + INTERVAL 45 DAY, 'open', @admin_id, NOW() - INTERVAL 2 DAY),
-- 草稿：还没发布，只有管理员能看到
(9002006, '「互联网+」创新创业大赛', '大创项目',
 '（草稿，信息还在完善中）',
 5, 2, NULL, NULL, NULL, NULL, 'draft', @admin_id, NOW() - INTERVAL 1 DAY);

-- ---------- 4. 队伍 ----------
-- 指导老师：陈岚（9001004）
INSERT INTO `apply_team`
  (`id`, `comp_id`, `team_name`, `project_intro`, `leader_user_id`, `teacher_user_id`, `apply_status`, `create_time`) VALUES
-- 比赛一（评审中）：6 支都通过了审核
(9003001, 9002001, '智联小队',       '基于物联网的教室空位实时查询系统',                 9001005, 9001004, 'teacher_pass', NOW() - INTERVAL 15 DAY),
(9003002, 9002001, '星火团队',       '校园二手书共享平台',                             9001006, 9001004, 'teacher_pass', NOW() - INTERVAL 15 DAY),
(9003003, 9002001, '码上出发',       '基于图像识别的食堂排队时长预测',                   9001007, 9001004, 'teacher_pass', NOW() - INTERVAL 14 DAY),
(9003004, 9002001, '青云计划',       '校园能耗监测与节能建议小程序',                   9001008, 9001004, 'teacher_pass', NOW() - INTERVAL 12 DAY),
(9003005, 9002001, '拾光工作室',     '基于位置服务的校园活动聚合平台',                 9001009, NULL,  'teacher_pass', NOW() - INTERVAL 11 DAY),
(9003006, 9002001, '北辰小分队',     '面向新生的校园导览问答机器人',                   9001010, NULL,  'teacher_pass', NOW() - INTERVAL 10 DAY),
-- 比赛二（报名中）：各种申报状态各一支
(9003007, 9002002, '递归不归队',     '一个还没写完的项目，队长还在编辑',               9001011, 9001004, 'draft',        NOW() - INTERVAL 4 DAY),
(9003008, 9002002, '动态规划小组',   '在线算法可视化学习平台',                         9001012, 9001004, 'submitted',    NOW() - INTERVAL 3 DAY),
(9003009, 9002002, '贪心不足队',     '选课助手',                                       9001013, 9001004, 'teacher_reject', NOW() - INTERVAL 3 DAY),
-- 比赛三（待评审）：3 支，都没打分
(9003010, 9002003, '深度探索者',     '基于大模型的校园政策问答助手',                   9001005, 9001004, 'teacher_pass', NOW() - INTERVAL 8 DAY),
(9003011, 9002003, '神经网络联盟',   '课堂注意力识别与提醒系统',                       9001006, 9001004, 'teacher_pass', NOW() - INTERVAL 7 DAY),
(9003012, 9002003, '智算先锋',       '手语实时翻译装置',                               9001007, 9001004, 'teacher_pass', NOW() - INTERVAL 6 DAY),
-- 比赛四（已结束）：3 支，全部评完，前两名并列
(9003013, 9002004, '建模一队',       '城市共享单车调度优化模型',                       9001008, 9001004, 'teacher_pass', NOW() - INTERVAL 35 DAY),
(9003014, 9002004, '建模二队',       '传染病传播动力学模型',                           9001009, 9001004, 'teacher_pass', NOW() - INTERVAL 35 DAY),
(9003015, 9002004, '建模三队',       '光伏发电功率预测模型',                           9001010, 9001004, 'teacher_pass', NOW() - INTERVAL 34 DAY);

UPDATE `apply_team` SET `reject_reason` = '项目介绍里没有说明核心技术方案，请补充后再提交' WHERE `id` = 9003009;

-- ---------- 5. 队伍成员 ----------
INSERT INTO `team_member` (`id`, `team_id`, `user_id`, `member_role`, `student_id`) VALUES
(9004001, 9003001, 9001005, 'leader',  'demo_stu01'), (9004002, 9003001, 9001011, 'member', 'demo_stu07'), (9004003, 9003001, 9001004, 'teacher', 'demo_tea04'),
(9004004, 9003002, 9001006, 'leader',  'demo_stu02'), (9004005, 9003002, 9001012, 'member', 'demo_stu08'), (9004006, 9003002, 9001004, 'teacher', 'demo_tea04'),
(9004007, 9003003, 9001007, 'leader',  'demo_stu03'), (9004008, 9003003, 9001013, 'member', 'demo_stu09'), (9004009, 9003003, 9001004, 'teacher', 'demo_tea04'),
(9004010, 9003004, 9001008, 'leader',  'demo_stu04'), (9004011, 9003004, 9001014, 'member', 'demo_stu10'), (9004012, 9003004, 9001004, 'teacher', 'demo_tea04'),
(9004013, 9003005, 9001009, 'leader',  'demo_stu05'),
(9004014, 9003006, 9001010, 'leader',  'demo_stu06'),
(9004015, 9003007, 9001011, 'leader',  'demo_stu07'), (9004016, 9003007, 9001004, 'teacher', 'demo_tea04'),
(9004017, 9003008, 9001012, 'leader',  'demo_stu08'), (9004018, 9003008, 9001015, 'member', 'demo_stu11'), (9004019, 9003008, 9001004, 'teacher', 'demo_tea04'),
(9004020, 9003009, 9001013, 'leader',  'demo_stu09'), (9004021, 9003009, 9001016, 'member', 'demo_stu12'), (9004022, 9003009, 9001004, 'teacher', 'demo_tea04'),
(9004023, 9003010, 9001005, 'leader',  'demo_stu01'), (9004024, 9003010, 9001009, 'member', 'demo_stu05'), (9004025, 9003010, 9001004, 'teacher', 'demo_tea04'),
(9004026, 9003011, 9001006, 'leader',  'demo_stu02'), (9004027, 9003011, 9001004, 'teacher', 'demo_tea04'),
(9004028, 9003012, 9001007, 'leader',  'demo_stu03'), (9004029, 9003012, 9001004, 'teacher', 'demo_tea04'),
(9004030, 9003013, 9001008, 'leader',  'demo_stu04'), (9004031, 9003013, 9001004, 'teacher', 'demo_tea04'),
(9004032, 9003014, 9001009, 'leader',  'demo_stu05'), (9004033, 9003014, 9001004, 'teacher', 'demo_tea04'),
(9004034, 9003015, 9001010, 'leader',  'demo_stu06'), (9004035, 9003015, 9001004, 'teacher', 'demo_tea04');

-- ---------- 6. 站内消息 ----------
-- 已同意的入队邀请（历史记录）
INSERT INTO `sys_message`
  (`id`, `receiver_user_id`, `sender_user_id`, `msg_type`, `team_id`, `invite_role`, `status`, `is_read`, `handle_time`, `create_time`) VALUES
(9005001, 9001004,  9001005, 'team_invite', 9003001, 'teacher', 'accepted', 1, NOW() - INTERVAL 15 DAY, NOW() - INTERVAL 15 DAY),
(9005002, 9001011,  9001005, 'team_invite', 9003001, 'member',  'accepted', 1, NOW() - INTERVAL 15 DAY, NOW() - INTERVAL 15 DAY),
(9005003, 9001012,  9001006, 'team_invite', 9003002, 'member',  'accepted', 1, NOW() - INTERVAL 15 DAY, NOW() - INTERVAL 15 DAY),
(9005004, 9001016,  9001013, 'team_invite', 9003009, 'member',  'accepted', 1, NOW() - INTERVAL 3 DAY,  NOW() - INTERVAL 3 DAY),
-- 待处理：许天佑（demo_stu08）邀请袁启航（demo_stu12）加入「动态规划小组」。
-- 用 demo_stu12 登录 → 消息中心 → 同意，就能看到自己加入了队伍
(9005005, 9001012,  9001008, 'team_invite', 9003008, 'member',  'pending',  0, NULL, NOW() - INTERVAL 1 DAY);

-- ---------- 7. 评委 ----------
INSERT INTO `competition_judge` (`id`, `comp_id`, `judge_user_id`, `create_user_id`) VALUES
(9006001, 9002001, 9001001, @admin_id), (9006002, 9002001, 9001002, @admin_id), (9006003, 9002001, 9001003, @admin_id),
(9006004, 9002003, 9001001, @admin_id), (9006005, 9002003, 9001002, @admin_id), (9006006, 9002003, 9001003, @admin_id),
(9006007, 9002004, 9001002, @admin_id), (9006008, 9002004, 9001003, @admin_id);

-- ---------- 8. 评分指标 ----------
INSERT INTO `review_criterion` (`id`, `comp_id`, `criterion_name`, `criterion_desc`, `score_max`, `sort`) VALUES
(9007001, 9002001, '创新性', '选题新颖，方案有自己的思考',       40, 0),
(9007002, 9002001, '可行性', '技术路线合理，能在校园里落地',   30, 1),
(9007003, 9002001, '完成度', '材料完整，演示效果清楚',         30, 2),
(9007004, 9002003, '创新性', NULL, 40, 0),
(9007005, 9002003, '技术实现', NULL, 40, 1),
(9007006, 9002003, '应用价值', NULL, 20, 2),
(9007007, 9002004, '模型与求解', '模型假设合理，求解过程严谨', 50, 0),
(9007008, 9002004, '论文质量', '结构清晰，表述准确',           50, 1);

-- ---------- 9. 评分 ----------
-- 比赛一：评委 王海(9001001) / 李静(9001002) / 张伟(9001003)
--   智联小队   三位都评完  85 / 89 / 82 → 85.33  第 3 名
--   星火团队   王海、李静评完 92 / 88，张伟还没评       → 90.00  第 1 名
--   码上出发   三位都评完  76 / 80 / 81 → 79.00  第 4 名
--   青云计划   三位都评完  89 / 85 / 88 → 87.33  第 2 名
--   拾光工作室 没人评                         → 未评
--   北辰小分队 王海只打了前两项（不算有效评分） → 未评
INSERT INTO `review_score` (`id`, `team_id`, `judge_user_id`, `criterion_id`, `score`, `comment`) VALUES
(9008001, 9003001, 9001001, 9007001, 34, '选题贴合校园实际'),
(9008002, 9003001, 9001001, 9007002, 25, NULL),
(9008003, 9003001, 9001001, 9007003, 26, NULL),
(9008004, 9003001, 9001002, 9007001, 36, '物联网方案完整'),
(9008005, 9003001, 9001002, 9007002, 26, NULL),
(9008006, 9003001, 9001002, 9007003, 27, NULL),
(9008007, 9003001, 9001003, 9007001, 33, NULL),
(9008008, 9003001, 9001003, 9007002, 24, '硬件成本可以再压一压'),
(9008009, 9003001, 9001003, 9007003, 25, NULL),
(9008010, 9003002, 9001001, 9007001, 37, '二手书流通是真实痛点'),
(9008011, 9003002, 9001001, 9007002, 27, NULL),
(9008012, 9003002, 9001001, 9007003, 28, NULL),
(9008013, 9003002, 9001002, 9007001, 35, NULL),
(9008014, 9003002, 9001002, 9007002, 26, NULL),
(9008015, 9003002, 9001002, 9007003, 27, NULL),
(9008016, 9003003, 9001001, 9007001, 30, '同类作品较多'),
(9008017, 9003003, 9001001, 9007002, 22, NULL),
(9008018, 9003003, 9001001, 9007003, 24, NULL),
(9008019, 9003003, 9001002, 9007001, 32, NULL),
(9008020, 9003003, 9001002, 9007002, 23, NULL),
(9008021, 9003003, 9001002, 9007003, 25, NULL),
(9008022, 9003003, 9001003, 9007001, 31, NULL),
(9008023, 9003003, 9001003, 9007002, 24, NULL),
(9008024, 9003003, 9001003, 9007003, 26, NULL),
(9008025, 9003004, 9001001, 9007001, 36, NULL),
(9008026, 9003004, 9001001, 9007002, 26, NULL),
(9008027, 9003004, 9001001, 9007003, 27, NULL),
(9008028, 9003004, 9001002, 9007001, 34, NULL),
(9008029, 9003004, 9001002, 9007002, 25, NULL),
(9008030, 9003004, 9001002, 9007003, 26, NULL),
(9008031, 9003004, 9001003, 9007001, 35, NULL),
(9008032, 9003004, 9001003, 9007002, 26, NULL),
(9008033, 9003004, 9001003, 9007003, 27, NULL),
(9008034, 9003006, 9001001, 9007001, 28, NULL),
(9008035, 9003006, 9001001, 9007002, 22, NULL);

-- 比赛四：评委 李静(9001002) / 张伟(9001003)
--   建模一队  82 / 81 → 81.50  并列第 1
--   建模二队  78 / 85 → 81.50  并列第 1
--   建模三队  65 / 69 → 67.00  第 3 名
INSERT INTO `review_score` (`id`, `team_id`, `judge_user_id`, `criterion_id`, `score`, `comment`) VALUES
(9008036, 9003013, 9001002, 9007007, 42, '调度模型考虑了潮汐需求'),
(9008037, 9003013, 9001002, 9007008, 40, NULL),
(9008038, 9003013, 9001003, 9007007, 40, NULL),
(9008039, 9003013, 9001003, 9007008, 41, '论文图表规范'),
(9008040, 9003014, 9001002, 9007007, 38, NULL),
(9008041, 9003014, 9001002, 9007008, 40, NULL),
(9008042, 9003014, 9001003, 9007007, 43, '参数敏感性分析做得很细'),
(9008043, 9003014, 9001003, 9007008, 42, NULL),
(9008044, 9003015, 9001002, 9007007, 30, '模型过于简单'),
(9008045, 9003015, 9001002, 9007008, 35, NULL),
(9008046, 9003015, 9001003, 9007007, 33, NULL),
(9008047, 9003015, 9001003, 9007008, 36, NULL);

-- ---------- 检查 ----------
SELECT `id`, `comp_name`,
       CASE
         WHEN `status` = 'draft' THEN '未发布'
         WHEN `start_time` > NOW() THEN '未开始'
         WHEN `end_time` >= NOW() THEN '报名中'
         WHEN `review_start` > NOW() THEN '待评审'
         WHEN `review_end` < NOW() THEN '已结束'
         ELSE '评审中'
       END AS `阶段`
FROM `competition` WHERE `id` BETWEEN 9002001 AND 9002999;
