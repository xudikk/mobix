import re

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Device


class DeviceView(APIView):
    """The app says where this person can be reached: POST {"fid": "...", "on": true}, false after logging out.

    Who it is comes from your REST framework's own authentication, never from the message."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        fid = data.get("fid")
        if not isinstance(fid, str) or not re.fullmatch(r"[\w:.\-]{8,255}", fid, re.ASCII):
            return Response({"fid": ["Not an address of Firebase."]}, status=400)
        if data.get("on", True) is False:
            Device.objects.filter(user=request.user, fid=fid).delete()
        else:                       # a phone belongs to who logged in last
            Device.objects.update_or_create(fid=fid, defaults={"user": request.user})
        return Response(status=204)
