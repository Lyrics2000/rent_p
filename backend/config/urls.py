
from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    path('admin/', admin.site.urls),
    path('i18n/',include('django.conf.urls.i18n')),
    path('auth/',include('account.urls',namespace="account")),
    path('',include('homepage.urls',namespace="homepage")),
    path('social-auth/', include('social_django.urls', namespace="social")),
    path('',include('bookings.urls',namespace="bookings")),
    path('',include('trust.urls',namespace="trust")),
    path('',include('growth.urls',namespace="growth")),
    path('',include('insights.urls',namespace="insights")),
    path('workspace/',include('workspace.urls',namespace="workspace")),
    path('payments/',include('payment.urls',namespace="payment"))
]

if settings.DEBUG:
    urlpatterns = urlpatterns + \
        static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns = urlpatterns + \
        static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
