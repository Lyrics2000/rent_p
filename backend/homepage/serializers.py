from django.db.models import fields
from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer
from .models import (
    Room,
    Building,
    Listing,
    Coordinated
)

class BuildingSerializer(GeoFeatureModelSerializer):
    class Meta:
        model = Building
        geo_field = "geom"
        fields = '__all__'

class RoomSerializer(serializers.ModelSerializer):
    location_name = serializers.CharField(source='building.location_name',read_only=True)
    card = serializers.ReadOnlyField()

    class Meta:
        model = Room
        depth = 1
        fields = '__all__'

class ListingSerializer(serializers.ModelSerializer):
    card = serializers.ReadOnlyField()

    class Meta:
        model = Listing
        fields = ['id','card']



class CoordinatedSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coordinated
        depth = 1
        fields = '__all__'



