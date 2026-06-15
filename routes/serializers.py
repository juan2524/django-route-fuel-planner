from rest_framework import serializers


class CoordinateSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=24.0, max_value=50.0)
    lon = serializers.FloatField(min_value=-125.0, max_value=-66.0)


class OptimizeRouteRequestSerializer(serializers.Serializer):
    start = serializers.JSONField()
    finish = serializers.JSONField()

    def validate_start(self, value):
        return self._validate_location(value, "start")

    def validate_finish(self, value):
        return self._validate_location(value, "finish")

    def _validate_location(self, value, field_name):
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            serializer = CoordinateSerializer(data=value)
            serializer.is_valid(raise_exception=True)
            return serializer.validated_data
        raise serializers.ValidationError(
            f"{field_name} must be a non-empty location string or an object with lat/lon."
        )
