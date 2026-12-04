from django.contrib import admin
from .models import Campaign, Recommendation

@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'total_users')
    list_filter = ('status',)
    search_fields = ('name',)

@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ('user', 'campaign', 'ai_action', 'status', 'access_level')
    list_filter = ('ai_action', 'status', 'campaign')
    search_fields = ('user__email', 'ai_citation')
