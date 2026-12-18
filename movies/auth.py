from rest_framework.authentication import BasicAuthentication


class QuietBasicAuthentication(BasicAuthentication):
    def authenticate_header(self, request):
        return 'XBasic realm="api"'