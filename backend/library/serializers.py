from rest_framework import serializers

from knowledge.explorer import describe_key

from .models import Bookmark, BookmarkCollection


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookmarkCollection
        fields = ['id', 'name', 'description', 'created_at']
        read_only_fields = ['id', 'created_at']
        extra_kwargs = {'description': {'max_length': 1000}}


class BookmarkSerializer(serializers.ModelSerializer):
    collection = serializers.PrimaryKeyRelatedField(
        queryset=BookmarkCollection.objects.none(), allow_null=True, required=False,
    )

    class Meta:
        model = Bookmark
        fields = ['id', 'target_key', 'kind', 'collection', 'note', 'label', 'created_at', 'updated_at']
        read_only_fields = ['id', 'target_key', 'kind', 'label', 'created_at', 'updated_at']
        extra_kwargs = {'note': {'max_length': 5000}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if request is not None:
            # Only the requesting user's own collections are valid targets.
            self.fields['collection'].queryset = BookmarkCollection.objects.filter(user=request.user)


class BookmarkCreateSerializer(BookmarkSerializer):
    class Meta(BookmarkSerializer.Meta):
        read_only_fields = ['id', 'kind', 'label', 'created_at', 'updated_at']

    def validate(self, attrs):
        described = describe_key(attrs['target_key'])
        if described is None:
            raise serializers.ValidationError({'target_key': 'Not a verse, hadith or tafsir key in published data.'})
        attrs['kind'], attrs['label'] = described
        return attrs


class ProgressSerializer(serializers.Serializer):
    position_key = serializers.CharField(max_length=255)
