CREATE TABLE lesson_classes (
    code text PRIMARY KEY,
    desk_count smallint NOT NULL CHECK (desk_count BETWEEN 1 AND 40)
);
CREATE TABLE desk_slips (
    class_code text NOT NULL REFERENCES lesson_classes(code),
    desk_no smallint NOT NULL CHECK (desk_no BETWEEN 1 AND 40),
    bank_code text NOT NULL REFERENCES model_banks(code),
    store_code text NOT NULL REFERENCES grain_stores(code),
    depth_left_mm numeric(5,2) NOT NULL CHECK (depth_left_mm BETWEEN 1 AND 20),
    depth_center_mm numeric(5,2) NOT NULL CHECK (depth_center_mm BETWEEN 1 AND 20),
    depth_right_mm numeric(5,2) NOT NULL CHECK (depth_right_mm BETWEEN 1 AND 20),
    early_lesson boolean NOT NULL DEFAULT false,
    far_from_cabinet boolean NOT NULL DEFAULT false,
    registered_by text NOT NULL REFERENCES users(username),
    PRIMARY KEY (class_code, desk_no),
    CHECK (NOT (early_lesson AND far_from_cabinet))
);
CREATE TABLE bag_labels (
    class_code text NOT NULL,
    desk_no smallint NOT NULL,
    estimate_g int NOT NULL CHECK (estimate_g > 0),
    bags smallint NOT NULL CHECK (bags >= 0),
    extra_bag boolean NOT NULL,
    reason text NOT NULL CHECK (reason IN ('base','early_lesson','far_from_cabinet','largest_remainder')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (class_code, desk_no),
    FOREIGN KEY (class_code, desk_no) REFERENCES desk_slips(class_code, desk_no)
);
CREATE TABLE trial_weighings (
    class_code text NOT NULL,
    desk_no smallint NOT NULL,
    actual_g int NOT NULL CHECK (actual_g > 0),
    weighed_by text NOT NULL REFERENCES users(username),
    PRIMARY KEY (class_code, desk_no),
    FOREIGN KEY (class_code, desk_no) REFERENCES bag_labels(class_code, desk_no)
);
