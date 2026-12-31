-- ==========================================
-- 建表脚本
-- 数据库已由 docker-compose 创建（teach_assistant），
-- 执行本脚本前请先连接到 teach_assistant 数据库
-- ==========================================

-- 开启 pgcrypto 扩展，用于后续生成密码的哈希值 (bcrypt)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ==========================================
-- 创建基础字典表 (科目)
-- ==========================================
CREATE TABLE IF NOT EXISTS subjects (
    subject_id SERIAL PRIMARY KEY,
    subject_name VARCHAR(20) NOT NULL UNIQUE
);
COMMENT ON TABLE subjects IS '科目字典表';
COMMENT ON COLUMN subjects.subject_name IS '科目名称(语文、数学等)';

-- ==========================================
-- 创建统一用户认证表 (负责登录与权限)
-- ==========================================
CREATE TABLE users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),  -- 内部身份，永不变更
    phone VARCHAR(20) NOT NULL UNIQUE,                   -- 登录凭证，可换绑
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK(role IN ('admin', 'teacher', 'student', 'sales')),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE users IS '统一用户认证表(教师/销售/管理员/学生登录用)';
COMMENT ON COLUMN users.password_hash IS '密码哈希值(使用pgcrypto生成)';
COMMENT ON COLUMN users.role IS '角色: admin(管理员), teacher(教师), sales(销售), student(学生)';

-- ==========================================
-- 创建业务基础表 (教师、学生)
-- ==========================================
CREATE TABLE IF NOT EXISTS teachers (
    teacher_id SERIAL PRIMARY KEY,
    user_id UUID NOT NULL UNIQUE REFERENCES users(user_id),
    name VARCHAR(20) NOT NULL,
    phone VARCHAR(20) UNIQUE NOT NULL,
    title VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE teachers IS '教师基础信息表';
COMMENT ON COLUMN teachers.user_id IS '关联的登录账号ID';

CREATE TABLE IF NOT EXISTS students (
    student_id SERIAL PRIMARY KEY,
    name VARCHAR(20) NOT NULL,
    grade VARCHAR(20) NOT NULL,
    phone VARCHAR(20) UNIQUE NOT NULL,
    parent_phone VARCHAR(20) UNIQUE,
    remark TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE students IS '学生基础信息表';

-- ==========================================
-- 创建关联表 (教师可授课程、学生报名)
-- ==========================================
CREATE TABLE IF NOT EXISTS teacher_subjects (
    teacher_id INT NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    subject_id INT NOT NULL REFERENCES subjects(subject_id) ON DELETE CASCADE,
    PRIMARY KEY (teacher_id, subject_id)
);
COMMENT ON TABLE teacher_subjects IS '教师教授科目表(多对多关联)';

CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id SERIAL PRIMARY KEY,
    student_id INT NOT NULL REFERENCES students(student_id),
    subject_id INT NOT NULL REFERENCES subjects(subject_id),
    teacher_id INT REFERENCES teachers(teacher_id),
    start_date DATE NOT NULL DEFAULT CURRENT_DATE,
    expire_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'active' CHECK(status IN ('active', 'expired', 'refunded')),
    remark TEXT,
    UNIQUE(student_id, subject_id)
);
COMMENT ON TABLE enrollments IS '学生报名/选课表(按时间收费)';
COMMENT ON COLUMN enrollments.expire_date IS '该科目的到期时间';
COMMENT ON COLUMN enrollments.status IS '状态: active(在读), expired(已过期), refunded(已退费)';

-- ==========================================
-- 创建学情记录表 (记录日常教学反馈与阶段评估)
-- ==========================================
CREATE TABLE IF NOT EXISTS learning_records (
    record_id SERIAL PRIMARY KEY,
    student_id INT NOT NULL REFERENCES students(student_id),
    subject_id INT NOT NULL REFERENCES subjects(subject_id),
    teacher_id INT NOT NULL REFERENCES teachers(teacher_id),
    
    -- 评估维度
    record_type VARCHAR(20) NOT NULL CHECK(record_type IN ('daily', 'weekly', 'monthly', 'term')), -- 记录类型：日常、周测、月报、阶段总结
    record_date DATE NOT NULL DEFAULT CURRENT_DATE, -- 记录日期
    
    -- 学情核心内容
    attendance_status VARCHAR(20) DEFAULT 'present' CHECK(attendance_status IN ('present', 'absent', 'late', 'leave')), -- 出勤状态
    class_performance TEXT,       -- 课堂表现（专注度、互动情况）
    knowledge_mastery TEXT,       -- 知识点掌握情况（薄弱点、进步点）
    next_step_plan TEXT,          -- 下一阶段学习规划建议
    
    -- 续费与沟通辅助字段
    risk_level VARCHAR(20) DEFAULT 'low' CHECK(risk_level IN ('low', 'medium', 'high')), -- 流失风险等级（低、中、高）
    parent_feedback TEXT,         -- 家长反馈
    student_feedback TEXT,        -- 学生反馈
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE learning_records IS '学情记录表(记录学生日常表现与阶段评估)';
COMMENT ON COLUMN learning_records.record_type IS '记录类型: daily(日常), weekly(周测), monthly(月报), term(阶段总结)';
COMMENT ON COLUMN learning_records.risk_level IS '流失风险等级: low(低), medium(中), high(高) - 用于辅助销售续费';