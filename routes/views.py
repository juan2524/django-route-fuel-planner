from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import OptimizeRouteRequestSerializer
from .services import RouteOptimizationError, optimize_route


class OptimizeRouteView(APIView):
    def post(self, request):
        serializer = OptimizeRouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            payload = optimize_route(
                start=serializer.validated_data["start"],
                finish=serializer.validated_data["finish"],
            )
        except RouteOptimizationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        return Response(payload)
