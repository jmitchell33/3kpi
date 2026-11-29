from django.contrib import admin

from . import models


@admin.register(models.Area)
class AreaAdmin(admin.ModelAdmin):
    list_display = ('name', 'realm', 'wizard', 'dungeon', 'room_count')
    list_filter = ('realm', 'dungeon')
    search_fields = ('name', 'wizard')


@admin.register(models.Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('roomID', 'room_short', 'parent_area')
    search_fields = ('room_short', 'roomID')
    list_select_related = ('parent_area',)
    autocomplete_fields = ('parent_area',)


class SightingInline(admin.TabularInline):
    model = models.MonsterSighting
    extra = 0
    fields = ('room', 'times_seen', 'most_at_once', 'first_seen', 'last_seen')
    readonly_fields = ('first_seen', 'last_seen')
    autocomplete_fields = ('room',)


@admin.register(models.Monster)
class MonsterAdmin(admin.ModelAdmin):
    list_display = ('short', 'parent_area', 'parent_room', 'scaler')
    search_fields = ('short', 'description')
    list_select_related = ('parent_area', 'parent_room')
    autocomplete_fields = ('parent_area', 'parent_room')
    inlines = (SightingInline,)


@admin.register(models.Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('short', 'type', 'slot', 'classification', 'parent_monster', 'parent_area')
    list_filter = ('type', 'slot', 'classification')
    search_fields = ('short', 'description')
    list_select_related = ('parent_monster', 'parent_area')
    autocomplete_fields = ('parent_monster', 'parent_area', 'parent_room')


@admin.register(models.Crafting_Component)
class ComponentAdmin(admin.ModelAdmin):
    list_display = ('component_name', 'min_level', 'max_level')
    search_fields = ('component_name',)


@admin.register(models.Crafting_Satchel)
class SatchelAdmin(admin.ModelAdmin):
    list_display = ('character', 'component', 'component_quality', 'quantity')
    list_filter = ('character', 'component_quality')


@admin.register(models.Eternal_Powers)
class EternalPowersAdmin(admin.ModelAdmin):
    list_display = ('character',)
    search_fields = ('character',)


admin.site.register(models.Monster_AttackType)


class EquipmentInline(admin.TabularInline):
    model = models.CharacterEquipment
    extra = 0
    fields = ('position', 'slot', 'item')


class InventoryInline(admin.TabularInline):
    model = models.CharacterInventory
    extra = 0
    fields = ('position', 'quantity', 'name', 'kept', 'state')


@admin.register(models.Character)
class CharacterAdmin(admin.ModelAdmin):
    list_display = ('name', 'level', 'guild', 'score_updated', 'stats_updated', 'equipment_updated', 'inventory_updated')
    search_fields = ('name', 'guild')
    inlines = (EquipmentInline, InventoryInline)
