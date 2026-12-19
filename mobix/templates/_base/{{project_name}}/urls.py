"""
URL configuration for the {{project_name}} project.

The `urlpatterns` list routes URLs to screens. Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path("", views.home, name="home")
Including another URLconf
    1. Import the include() function: from mobix.urls import include, path
    2. Add a URL to urlpatterns:  path("blog/", include("blog.urls"))
"""

from mobix.urls import include, path

urlpatterns = [
    path("", include("{{main_app}}.urls")),
    path("accounts/", include("mobix.auth.urls")),   # login, register, account
]
