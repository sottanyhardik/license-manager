from rest_framework import routers

from .views import ParserDocumentViewSet

app_name = "dfia_parser"
router = routers.DefaultRouter()
router.register(r"documents", ParserDocumentViewSet, basename="documents")
urlpatterns = router.urls
