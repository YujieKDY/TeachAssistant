USE DATABASE teach_assistant;

INSERT INTO subjects (subject_name) VALUES
('语文'),
('数学'),
('英语'),
('物理'),
('化学'),
('生物'),
('历史'),
('地理'),
('政治');

INSERT INTO users (username, password_hash, full_name, phone, role) VALUES
('admin', crypt('admin123', gen_salt('bf')), '管理员', '1234567890', 'admin'),
('teacher1', crypt('teacher123', gen_salt('bf')), '教师测试账号一', '1234567891', 'teacher'),
('teacher2', crypt('teacher123', gen_salt('bf')), '教师测试账号二', '1234567892', 'teacher'),
('sales1', crypt('sales123', gen_salt('bf')), '销售测试账号', '1234567893', 'sales');