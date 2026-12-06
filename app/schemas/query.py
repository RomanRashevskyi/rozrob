from enum import StrEnum


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


class CourseSortField(StrEnum):
    ID = "id"
    TITLE = "title"
    CREATED_AT = "created_at"


class LessonSortField(StrEnum):
    ID = "id"
    TITLE = "title"
    ORDER_INDEX = "order_index"
    CREATED_AT = "created_at"


class EnrollmentSortField(StrEnum):
    ID = "id"
    ENROLLED_AT = "enrolled_at"
