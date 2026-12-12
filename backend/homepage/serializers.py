from rest_framework import serializers

from .models import Listing, Room


# Only what a card shows. The other columns hold things like the owner's account number.
class RoomSerializer(serializers.ModelSerializer):
    card = serializers.ReadOnlyField()

    class Meta:
        model = Room
        fields = ['id', 'card']


class ListingSerializer(serializers.ModelSerializer):
    card = serializers.ReadOnlyField()

    class Meta:
        model = Listing
        fields = ['id', 'card']
