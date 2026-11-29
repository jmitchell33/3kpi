from rest_framework.pagination import PageNumberPagination


class Pagination(PageNumberPagination):
    """Lists come back a page at a time: {"count", "next", "previous", "results"}.

    100 per page by default, ?page_size= up to 500, so one request can't pull a
    whole table. The frontend follows "next" to get the rest.
    """

    page_size = 100
    page_size_query_param = 'page_size'
    max_page_size = 500
