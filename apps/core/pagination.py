from rest_framework.pagination import CursorPagination, PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size_query_param = 'page_size'
    max_page_size = 100


class LongListCursorPagination(CursorPagination):
    """Cursor pagination for long, append-only lists (files, audit log)."""

    ordering = '-created_at'
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 200
