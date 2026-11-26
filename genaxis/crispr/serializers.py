import copy

from django.urls import reverse
from rest_framework import serializers

from . import engine
from .models import CrisprEdit, Gene, Species


class SpeciesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Species
        fields = '__all__'


class GeneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Gene
        fields = '__all__'

    def validate_sequence(self, value):
        if not value:
            return value
        try:
            return engine.clean_sequence(value)
        except engine.CrisprError as exc:
            raise serializers.ValidationError(str(exc))


class CrisprEditSerializer(serializers.ModelSerializer):
    gene = GeneSerializer(read_only=True)
    gene_id = serializers.PrimaryKeyRelatedField(
        queryset=Gene.objects.all(), write_only=True, source="gene")
    view_url = serializers.SerializerMethodField()

    class Meta:
        model = CrisprEdit
        fields = [
            'id', 'gene', 'gene_id', 'target_sequence', 'replacement_sequence', 'mode', 'pam',
            'indel', 'hdr_delete', 'seed', 'strand', 'cut_position', 'effect',
            'edited_sequence', 'original_protein', 'edited_protein', 'report',
            'view_url', 'created_at',
        ]
        read_only_fields = ['strand', 'cut_position', 'effect', 'edited_sequence',
                            'original_protein', 'edited_protein', 'report', 'created_at']

    def get_view_url(self, obj):
        request = self.context.get("request")
        url = reverse("edit-detail", args=[obj.pk])
        return request.build_absolute_uri(url) if request else url

    def validate(self, attrs):
        # Dry-run the simulation so bad guides/donors become 400s, not 500s.
        if self.instance:
            probe = copy.copy(self.instance)
            for key, value in attrs.items():
                setattr(probe, key, value)
        else:
            probe = CrisprEdit(**attrs)
        try:
            probe.run_simulation()
        except engine.CrisprError as exc:
            raise serializers.ValidationError(str(exc))
        return attrs


class SimulationRequestSerializer(serializers.Serializer):
    sequence = serializers.CharField()
    guide = serializers.CharField(required=False, allow_blank=True,
                                  help_text="20-nt protospacer; omit to list candidate guides")
    pam = serializers.CharField(default="NGG")
    mode = serializers.ChoiceField(choices=["nhej", "hdr"], default="nhej")
    indel = serializers.IntegerField(required=False, allow_null=True, min_value=-50, max_value=50)
    seed = serializers.IntegerField(required=False, allow_null=True)
    donor = serializers.CharField(required=False, allow_blank=True, default="")
    hdr_delete = serializers.IntegerField(required=False, min_value=0, default=0)

    def validate_sequence(self, value):
        try:
            return engine.clean_sequence(value)
        except engine.CrisprError as exc:
            raise serializers.ValidationError(str(exc))
