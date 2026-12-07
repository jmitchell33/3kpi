import json

from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from . import models


class ApiTestBase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('tintin')
        self.token = Token.objects.create(user=self.user)
        self.area = models.Area.objects.create(name='Mystic Forest', realm='Fantasy')
        self.room = models.Room.objects.create(roomID=1234, parent_area=self.area, room_short='A clearing')

    def auth(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')


class AuthTests(ApiTestBase):
    def test_reads_are_public(self):
        res = self.client.get('/api/area/')
        self.assertEqual(res.status_code, 200)

    def test_writes_need_a_token(self):
        res = self.client.post('/api/area/', {'name': 'Nowhere'}, format='json')
        self.assertEqual(res.status_code, 401)
        self.assertFalse(models.Area.objects.filter(name='Nowhere').exists())

    def test_bad_token_is_refused(self):
        self.client.credentials(HTTP_AUTHORIZATION='Token not-a-real-token')
        res = self.client.post('/api/area/', {'name': 'Nowhere'}, format='json')
        self.assertEqual(res.status_code, 401)

    def test_deletes_need_a_token(self):
        res = self.client.delete(f'/api/area/{self.area.pk}/')
        self.assertEqual(res.status_code, 401)
        self.assertTrue(models.Area.objects.filter(pk=self.area.pk).exists())

    def test_token_can_write(self):
        self.auth()
        res = self.client.post('/api/area/', {'name': 'Nowhere'}, format='json')
        self.assertEqual(res.status_code, 201)

    def test_token_cannot_change_or_delete(self):
        # A 3kdb token can add records, but a leaked one can't edit or wipe them
        self.auth()
        res = self.client.patch(f'/api/area/{self.area.pk}/', {'name': 'Renamed'}, format='json')
        self.assertEqual(res.status_code, 403)
        res = self.client.put(f'/api/area/{self.area.pk}/', {'name': 'Renamed'}, format='json')
        self.assertEqual(res.status_code, 403)
        res = self.client.delete(f'/api/area/{self.area.pk}/')
        self.assertEqual(res.status_code, 403)
        self.assertEqual(models.Area.objects.get(pk=self.area.pk).name, 'Mystic Forest')

    def test_staff_can_change_and_delete(self):
        self.user.is_staff = True
        self.user.save()
        self.auth()
        res = self.client.patch(f'/api/area/{self.area.pk}/', {'name': 'Renamed'}, format='json')
        self.assertEqual(res.status_code, 200)
        res = self.client.delete(f'/api/room/{self.room.pk}/')
        self.assertEqual(res.status_code, 204)


class PaginationTests(ApiTestBase):
    def test_lists_are_paginated_and_capped(self):
        models.Area.objects.bulk_create([models.Area(name=f'Area {n}') for n in range(120)])
        res = self.client.get('/api/area/')
        self.assertEqual(res.data['count'], 121)
        self.assertEqual(len(res.data['results']), 100)
        self.assertIsNotNone(res.data['next'])
        res = self.client.get('/api/area/?page_size=100000')
        self.assertEqual(len(res.data['results']), 121)
        models.Area.objects.bulk_create([models.Area(name=f'More {n}') for n in range(500)])
        res = self.client.get('/api/area/?page_size=100000')
        self.assertEqual(len(res.data['results']), 500)


class RoomTests(ApiTestBase):
    def test_room_with_known_area(self):
        self.auth()
        res = self.client.post('/api/room/', {'roomID': 99, 'parent_area': 'Mystic Forest', 'room_short': 'A path'}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(models.Room.objects.get(roomID=99).parent_area, self.area)
        self.assertNotIn('warnings', res.data)

    def test_room_with_unknown_area_is_saved_with_warning(self):
        # This used to return a 500
        self.auth()
        res = self.client.post('/api/room/', {'roomID': 98, 'parent_area': 'Atlantis', 'room_short': 'Wet'}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertIsNone(models.Room.objects.get(roomID=98).parent_area)
        self.assertIn("No area named 'Atlantis'", res.data['warnings'])

    def test_room_with_bad_vnum_is_a_400(self):
        self.auth()
        res = self.client.post('/api/room/', {'roomID': 'abc', 'room_short': 'Bad'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('roomID', res.data)


class MonsterTests(ApiTestBase):
    def test_monster_links_area_and_room(self):
        self.auth()
        res = self.client.post('/api/monster/', {
            'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'Fire Elemental',
            'size': '0', 'scaler': '0', 'notes': 'None', 'description': 'Hot.',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        mob = models.Monster.objects.get(pk=res.data['id'])
        self.assertEqual(mob.parent_area, self.area)
        self.assertEqual(mob.parent_room, self.room)

    def test_monster_in_an_unstored_room_adds_the_room(self):
        self.auth()
        res = self.client.post('/api/monster/', {'roomID': 5, 'parent_area': 'Mystic Forest', 'short': 'Bat'}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['warnings'], ["Room 5 wasn't stored yet, added it with just its number"])
        room = models.Room.objects.get(roomID=5)
        self.assertEqual(room.parent_area, self.area)
        self.assertEqual(models.Monster.objects.get(short='Bat').parent_room, room)
        # Posting the room later fills it in, still one record
        self.client.post('/api/room/', {'roomID': 5, 'room_short': 'A cave'}, format='json')
        self.assertEqual(models.Room.objects.filter(roomID=5).count(), 1)
        self.assertEqual(models.Room.objects.get(roomID=5).room_short, 'A cave')

    def test_monster_without_short_is_a_400(self):
        self.auth()
        res = self.client.post('/api/monster/', {'parent_area': 'Mystic Forest'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('short', res.data)


class ItemTests(ApiTestBase):
    def test_item_from_look(self):
        # The fields jsonFormatItem sends, as strings the way TinTin writes them
        self.auth()
        mob = models.Monster.objects.create(short='Fire Elemental', parent_area=self.area)
        res = self.client.post('/api/item/', {
            'short': "Sword of 'Fire'", 'description': 'A "blazing" sword; hot.', 'type': 'w',
            'weapon_type': 'sword', 'slot': 'Weapon', 'edged': '20', 'blunt': '0', 'fire': '30',
            'smd': '0', 'block': '0', 'legendary': '1', 'standard_resist_range': '1',
            'weight': 'It looks heavy.', 'bind_on_equip': '0', 'unbreakable': '1',
            'classification': 'Legendary', 'level_required': '1', 'monster_short': 'Fire Elemental',
            'parent_area': 'Mystic Forest', 'roomID': '1234',
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        item = models.Item.objects.get(pk=res.data['id'])
        self.assertEqual(item.short, "Sword of 'Fire'")
        self.assertEqual(item.description, 'A "blazing" sword; hot.')
        self.assertEqual(item.fire, 30)
        self.assertTrue(item.legendary)
        self.assertTrue(item.unbreakable)
        self.assertEqual(item.parent_monster, mob)
        self.assertEqual(item.parent_room, self.room)

    def test_item_bad_choice_is_a_400(self):
        # This used to return a 421
        self.auth()
        res = self.client.post('/api/item/', {'short': 'Rock', 'slot': 'Tail'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('slot', res.data)


class EternalTests(ApiTestBase):
    def test_first_post_creates_then_updates(self):
        self.auth()
        res = self.client.post('/api/eternal_powers/', {'character': 'toren', 'heal': True}, format='json')
        self.assertEqual(res.status_code, 201)
        res = self.client.post('/api/eternal_powers/', {'character': 'toren', 'heal': False, 'fry': True}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(models.Eternal_Powers.objects.filter(character='toren').count(), 1)
        row = models.Eternal_Powers.objects.get(character='toren')
        self.assertFalse(row.heal)
        self.assertTrue(row.fry)

    def test_missing_character_is_a_400(self):
        self.auth()
        res = self.client.post('/api/eternal_powers/', {'heal': True}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_bad_cooldown_is_a_400(self):
        self.auth()
        res = self.client.post('/api/eternal_powers/', {'character': 'toren', 'cooldown_heal': 'soon'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('cooldown_heal', res.data)


class SatchelTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        models.Crafting_Component.objects.create(component_name='ruby', min_level=1, max_level=10)
        models.Crafting_Component.objects.create(component_name='tigers eye', min_level=1, max_level=10)

    def entry(self, component, quality, qty):
        # scripts/3kpiConnector_crafting.py sends each entry as a JSON string
        return json.dumps({'character': 'toren', 'component': component, 'component_quality': quality, 'quantity': qty})

    def test_creates_then_updates(self):
        self.auth()
        res = self.client.post('/api/satchel/', [self.entry('Ruby', 'good', 3), self.entry('tigers eye', 'poor', 1)], format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data['created'], res.data['updated']), (2, 0))
        res = self.client.post('/api/satchel/', [self.entry('ruby', 'good', 7)], format='json')
        self.assertEqual((res.data['created'], res.data['updated']), (0, 1))
        self.assertEqual(models.Crafting_Satchel.objects.get(component__component_name='ruby').quantity, 7)

    def test_things_that_arent_components_are_skipped(self):
        # A satchel also holds bars, vegetables and tears. Those are listed, the rest is saved
        self.auth()
        res = self.client.post('/api/satchel/', [
            self.entry('ruby', 'good', 3), self.entry('Asparagus', 'good', 1),
            self.entry('Chaostone Bar', 'legendary', 42), self.entry('asparagus', 'poor', 2),
        ], format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['created'], 1)
        self.assertEqual(res.data['skipped'], ['asparagus', 'chaostone bar'])
        self.assertEqual(models.Crafting_Satchel.objects.count(), 1)

    def test_a_bad_entry_saves_nothing(self):
        self.auth()
        res = self.client.post('/api/satchel/', [self.entry('ruby', 'good', 3), self.entry('tigers eye', 'shiny', 1)], format='json')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data['entry']), '2')
        self.assertEqual(models.Crafting_Satchel.objects.count(), 0)

    def test_dict_entries_work_too(self):
        self.auth()
        res = self.client.post('/api/satchel/', [{'character': 'toren', 'component': 'ruby', 'component_quality': 'good', 'quantity': 2}], format='json')
        self.assertEqual(res.status_code, 200)

    def test_not_a_list_is_a_400(self):
        self.auth()
        res = self.client.post('/api/satchel/', {'character': 'toren'}, format='json')
        self.assertEqual(res.status_code, 400)


class MonsterAttackTests(ApiTestBase):
    def test_route_exists_and_saves(self):
        self.auth()
        mob = models.Monster.objects.create(short='Fire Elemental')
        res = self.client.post('/api/monster_attack/', {'parent_monster': mob.pk, 'damage_type': 'fire', 'attack_type': 'Special'}, format='json')
        self.assertEqual(res.status_code, 201)


class DedupeTests(ApiTestBase):
    """Posting the same room, monster or item again updates it instead of copying it."""

    def post(self, endpoint, body):
        self.auth()
        return self.client.post(f'/api/{endpoint}/', body, format='json')

    def test_room_posted_again_is_updated(self):
        res = self.post('room', {'roomID': 1234, 'parent_area': 'Mystic Forest', 'room_short': 'A bigger clearing'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], 'updated')
        self.assertEqual(models.Room.objects.filter(roomID=1234).count(), 1)
        self.assertEqual(models.Room.objects.get(roomID=1234).room_short, 'A bigger clearing')

    def test_room_update_keeps_a_known_area(self):
        res = self.post('room', {'roomID': 1234, 'parent_area': 'Atlantis', 'room_short': 'A clearing'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(models.Room.objects.get(roomID=1234).parent_area, self.area)

    def test_same_monster_twice_is_one_record(self):
        mob = {'roomID': 1234, 'parent_area': 'Mystic Forest', 'short': 'A zombie', 'description': 'It shambles.'}
        first = self.post('monster', mob)
        again = self.post('monster', {**mob, 'short': 'a  zombie'})  # case and spacing don't matter
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.data['id'], again.data['id'])
        self.assertEqual(models.Monster.objects.count(), 1)

    def test_same_name_different_monster(self):
        self.post('monster', {'parent_area': 'Mystic Forest', 'short': 'A zombie', 'description': 'It shambles.'})
        self.post('monster', {'parent_area': 'Mystic Forest', 'short': 'A zombie', 'description': 'It is on fire.'})
        models.Area.objects.create(name='Graveyard')
        self.post('monster', {'parent_area': 'Graveyard', 'short': 'A zombie', 'description': 'It shambles.'})
        self.assertEqual(models.Monster.objects.filter(short='A zombie').count(), 3)

    def test_monster_seen_in_another_room_moves(self):
        models.Room.objects.create(roomID=1235, parent_area=self.area, room_short='A path')
        mob = {'parent_area': 'Mystic Forest', 'short': 'A wolf', 'description': 'Grey.'}
        self.post('monster', {**mob, 'roomID': 1234})
        self.post('monster', {**mob, 'roomID': 1235})
        self.assertEqual(models.Monster.objects.get(short='A wolf').parent_room.roomID, 1235)
        # A post without a room doesn't wipe the room
        self.post('monster', mob)
        self.assertEqual(models.Monster.objects.get(short='A wolf').parent_room.roomID, 1235)

    def test_same_item_twice_is_one_record(self):
        sword = {'short': 'A sword', 'type': 'w', 'slot': 'Weapon', 'edged': '20', 'fire': '5'}
        first = self.post('item', sword)
        again = self.post('item', {**sword, 'roomID': 1234})
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(models.Item.objects.count(), 1)
        self.assertEqual(models.Item.objects.get().parent_room, self.room)

    def test_same_name_different_numbers_is_the_same_item(self):
        # Numbers depend on who examines it (Appraisal, lore), so they update the item
        self.post('item', {'short': 'A sword', 'slot': 'Weapon', 'edged': '20'})
        self.post('item', {'short': 'A sword', 'slot': 'Weapon', 'edged': '25'})
        self.assertEqual(models.Item.objects.filter(short='A sword').count(), 1)
        self.assertEqual(models.Item.objects.get(short='A sword').edged, 25)

    def test_same_name_different_description_is_a_different_item(self):
        self.post('item', {'short': 'A sword', 'description': 'Rusty.'})
        self.post('item', {'short': 'A sword', 'description': 'Gleaming.'})
        self.assertEqual(models.Item.objects.filter(short='A sword').count(), 2)

    def test_editing_in_the_admin_keeps_the_fingerprint_current(self):
        item = models.Item.objects.create(short='A shield', slot='Shield', description='Round.')
        before = item.fingerprint
        item.description = 'Round and dented.'
        item.save()
        self.assertNotEqual(item.fingerprint, before)
        self.assertEqual(item.fingerprint, models.item_fingerprint(item))


class MonsterItemLinkTests(ApiTestBase):
    def test_item_links_to_the_monster_in_its_own_area(self):
        other = models.Area.objects.create(name='Graveyard')
        here = models.Monster.objects.create(short='A zombie', description='Shambles.', parent_area=self.area)
        models.Monster.objects.create(short='A zombie', description='Rots.', parent_area=other)
        self.auth()
        res = self.client.post('/api/item/', {'short': 'A rusty axe', 'monster_short': 'A zombie', 'parent_area': 'Mystic Forest'}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(models.Item.objects.get(pk=res.data['id']).parent_monster, here)


class SightingTests(ApiTestBase):
    """Each room a monster is posted from is a sighting, so its spread can be seen."""

    def setUp(self):
        super().setUp()
        self.auth()
        self.mob = {'parent_area': 'Mystic Forest', 'short': 'A zombie', 'description': 'It shambles.'}

    def post_from(self, vnum, **extra):
        return self.client.post('/api/monster/', {**self.mob, 'roomID': vnum, **extra}, format='json')

    def test_rooms_and_counts(self):
        self.post_from(1234, copies=3)
        self.post_from(1234, copies=5)
        self.post_from(1234, copies=2)
        self.post_from(2000)
        mob = models.Monster.objects.get(short='A zombie')
        here = mob.sightings.get(room__roomID=1234)
        self.assertEqual((here.times_seen, here.most_at_once), (3, 5))
        self.assertEqual(mob.sightings.get(room__roomID=2000).times_seen, 1)

        res = self.client.get(f'/api/monster/{mob.pk}/')
        self.assertEqual((res.data['rooms_seen'], res.data['times_seen']), (2, 4))
        first = res.data['sightings'][0]
        self.assertEqual((first['roomID'], first['room_short'], first['area'], first['times_seen']),
                         (1234, 'A clearing', 'Mystic Forest', 3))

    def test_list_has_counts_but_not_the_rooms(self):
        self.post_from(1234)
        self.post_from(2000)
        res = self.client.get('/api/monster/')
        row = res.data['results'][0]
        self.assertEqual((row['rooms_seen'], row['times_seen']), (2, 2))
        self.assertNotIn('sightings', row)

    def test_no_room_no_sighting(self):
        self.client.post('/api/monster/', self.mob, format='json')
        self.assertEqual(models.MonsterSighting.objects.count(), 0)
        res = self.client.get('/api/monster/')
        self.assertEqual((res.data['results'][0]['rooms_seen'], res.data['results'][0]['times_seen']), (0, 0))

    def test_bad_copies_counts_as_one(self):
        self.post_from(1234, copies='lots')
        self.assertEqual(models.MonsterSighting.objects.get().most_at_once, 1)

    def test_different_monsters_same_room(self):
        self.post_from(1234)
        self.client.post('/api/monster/', {**self.mob, 'description': 'It is on fire.', 'roomID': 1234}, format='json')
        self.assertEqual(models.MonsterSighting.objects.filter(room=self.room).count(), 2)


class AdamantiumTests(ApiTestBase):
    def test_adamantium_shards_found_by_the_games_spelling(self):
        models.Crafting_Component.objects.create(component_name='adamantium shards', min_level=55, max_level=65)
        self.auth()
        entry = json.dumps({'character': 'toren', 'component': 'Adamantium Shards', 'component_quality': 'good', 'quantity': 6})
        res = self.client.post('/api/satchel/', [entry], format='json')
        self.assertEqual((res.status_code, res.data['created']), (200, 1))
        self.assertNotIn('skipped', res.data)


class ComponentTests(ApiTestBase):
    def test_add_a_new_component_then_update_it(self):
        self.auth()
        res = self.client.post('/api/crafting_components/', {'component_name': 'Fava Bean', 'min_level': '60', 'max_level': '65'}, format='json')
        self.assertEqual(res.status_code, 201)
        res = self.client.post('/api/crafting_components/', {'component_name': "fava  bean", 'min_level': 61, 'max_level': 66}, format='json')
        self.assertEqual(res.status_code, 200)
        c = models.Crafting_Component.objects.get()
        self.assertEqual((c.component_name, c.min_level, c.max_level), ('fava bean', 61, 66))

    def test_apostrophes_are_dropped_so_satchel_posts_find_it(self):
        self.auth()
        self.client.post('/api/crafting_components/', {'component_name': "Cancer's Tears", 'min_level': 70, 'max_level': 80}, format='json')
        entry = json.dumps({'character': 'toren', 'component': 'Cancers Tears', 'component_quality': 'good', 'quantity': 12})
        res = self.client.post('/api/satchel/', [entry], format='json')
        self.assertEqual(res.data['created'], 1)

    def test_needs_a_token_and_levels(self):
        res = self.client.post('/api/crafting_components/', {'component_name': 'kiwi', 'min_level': 1, 'max_level': 2}, format='json')
        self.assertEqual(res.status_code, 401)
        self.auth()
        res = self.client.post('/api/crafting_components/', {'component_name': 'kiwi'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('min_level', res.data)


class CharacterTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        ruby = models.Crafting_Component.objects.create(component_name='ruby', min_level=80, max_level=90)
        kiwi = models.Crafting_Component.objects.create(component_name='kiwi', min_level=1, max_level=5)
        for quality, qty in (('good', 3), ('poor', 2)):
            models.Crafting_Satchel.objects.create(character='byron', component=ruby, component_quality=quality, quantity=qty)
        models.Crafting_Satchel.objects.create(character='byron', component=kiwi, component_quality='legendary', quantity=1)
        models.Eternal_Powers.objects.create(character='byron', heal=True)
        models.Eternal_Powers.objects.create(character='toren')

    def test_list(self):
        res = self.client.get('/api/characters/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, [
            {'name': 'byron', 'has_eternal_powers': True, 'satchel_entries': 3, 'level': None, 'guild': ''},
            {'name': 'toren', 'has_eternal_powers': True, 'satchel_entries': 0, 'level': None, 'guild': ''},
        ])

    def test_one_character(self):
        res = self.client.get('/api/characters/Byron/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['name'], 'byron')
        self.assertTrue(res.data['eternal_powers']['heal'])
        self.assertEqual(res.data['satchel'], [
            {'component': 'kiwi', 'min_level': 1, 'max_level': 5, 'legendary': 1, 'superior': 0, 'good': 0, 'average': 0, 'poor': 0, 'total': 1},
            {'component': 'ruby', 'min_level': 80, 'max_level': 90, 'legendary': 0, 'superior': 0, 'good': 3, 'average': 0, 'poor': 2, 'total': 5},
        ])

    def test_unknown_character(self):
        self.assertEqual(self.client.get('/api/characters/nobody/').status_code, 404)

    def test_no_profile_yet(self):
        self.assertIsNone(self.client.get('/api/characters/toren/').data['profile'])


class CharacterPostTests(ApiTestBase):
    """apiPostCharacter: score fields plus the raw stats, eq and i lines, as 3kdb trims them."""

    STATS = ['Ability Stats for Byron', 'Stat           Value  Real  Adj', '-------------------------------',
             'Strength     :   303  (275) +28', 'Dexterity    :   399  (275) +124', 'Max HP       :  8450  (4094) +4356']
    EQ = ['Wielded:      The Rod of Lordly Might', 'On fingers:   Ring of Spite, tiger\'s eye (malevolent)',
          'Ceramic Ring of Pickling', 'Ring of Hearts', 'Unknown:      Zelligar\'s Headband -=|[.oOo.]|=-',
          'Resistances:  High  High  High  Low']
    INV = ['# Item', '-- -------------------------------------------------------------',
           '11 A Nasty Turkey Waddle.', '1 *Gauntlets of Blood (worn on hands).',
           '1 *Balangool Armour (Bright Green Aura) (gemchanted with legendary major',
           'insight) (worn adhered to skin).', '2 *holy torch (lit).',
           '81050 coins (weightless)', 'You are collapsing under your load.']

    def body(self, **extra):
        b = {'name': 'Byron', 'has_score': '1', 'level': '150', 'level_title': 'the Legend', 'guild': 'Bard',
             'guild_level': '45', 'kills': '1,234', 'deaths': '7', 'explore': '42.5%'}
        b.update({f'stats_{n}': line for n, line in enumerate(self.STATS, 1)})
        b.update({f'eq_{n}': line for n, line in enumerate(self.EQ, 1)})
        b.update({f'inv_{n}': line for n, line in enumerate(self.INV, 1)})
        b.update(extra)
        return b

    def test_post_and_read_back(self):
        self.auth()
        res = self.client.post('/api/characters/', self.body(), format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['parts'], ['score', 'stats', 'equipment (5)', 'inventory (4)'])

        page = self.client.get('/api/characters/byron/').data
        p = page['profile']
        self.assertEqual((p['level'], p['guild'], p['kills'], p['deaths']), (150, 'Bard', 1234, 7))
        self.assertEqual((p['strength'], p['strength_real'], p['max_hp'], p['max_hp_real']), (303, 275, 8450, 4094))
        self.assertEqual(p['resistances'], 'High High High Low')
        self.assertEqual([e['slot'] for e in p['equipment']], ['Wielded', 'On fingers', 'On fingers', 'On fingers', 'Unknown'])
        self.assertEqual(p['inventory'][2], {'quantity': 1, 'name': 'Balangool Armour (Bright Green Aura) (gemchanted with legendary major insight)', 'kept': True, 'state': 'worn adhered to skin', 'item_id': None, 'items': 0})
        self.assertEqual(p['inventory'][3]['state'], 'lit')
        self.assertEqual((p['coins'], p['encumbrance']), (81050, 'collapsing under your load'))
        listed = self.client.get('/api/characters/').data
        self.assertEqual((listed[0]['name'], listed[0]['level'], listed[0]['guild']), ('byron', 150, 'Bard'))

    def test_a_new_eq_replaces_the_old(self):
        self.auth()
        self.client.post('/api/characters/', self.body(), format='json')
        res = self.client.post('/api/characters/', {'name': 'byron', 'eq_1': 'Head:         A paper hat'}, format='json')
        self.assertEqual((res.status_code, res.data['parts']), (200, ['equipment (1)']))
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual(p['equipment'], [{'slot': 'Head', 'item': 'A paper hat', 'item_id': None, 'items': 0}])
        # Parts not posted are kept
        self.assertEqual((p['strength'], len(p['inventory'])), (303, 4))

    def test_needs_a_token_and_a_name(self):
        self.assertEqual(self.client.post('/api/characters/', self.body(), format='json').status_code, 401)
        self.auth()
        self.assertEqual(self.client.post('/api/characters/', {'level': 1}, format='json').status_code, 400)


class ScoreAndGuildScoreTests(ApiTestBase):
    SCORE = [
        'BBB Byron Brings Bloodbaths to Elevator Shafts (demonic)',
        'Str: 321 (275)  Level    : Avatar (142)          Exp    : 11,444,046,127,104',
        'Wis: 444 (275)  Guild    : Bard (101)            Bank   : 149,683,108',
        'Hps  :  8000 / 7940  Deaths   : 2636             You are: Extremely drunk',
        'Sps  :  3834 / 3873  Kills    : 633949           You are: Able to drink tons',
        'Resistances:   High  High  High',
    ]
    GS = [
        '--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=',
        '-= Byron the Blade of the Celestial Harmonies                            =-',
        '-=                                                                       =-',
        '-=  Guild Level  : 101  Luck: 6   GXP : 1,018,472,368   GXP/hr : 57,034  =-',
        '-=  Alacrity       : 14/14(-)         Harmony        : 90/90(-)          =-',
        '--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=--=',
    ]

    def test_score_lines_fill_the_profile(self):
        self.auth()
        body = {'name': 'byron', **{f'score_{n}': l for n, l in enumerate(self.SCORE, 1)},
                **{f'gs_{n}': l for n, l in enumerate(self.GS, 1)}}
        res = self.client.post('/api/characters/', body, format='json')
        self.assertEqual(res.data['parts'], ['score', 'guild score'])
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual(p['title'], 'BBB Byron Brings Bloodbaths to Elevator Shafts (demonic)')
        self.assertEqual((p['level'], p['level_title'], p['guild'], p['guild_level'], p['kills'], p['deaths']),
                         (142, 'Avatar', 'Bard', '101', 633949, 2636))
        details = p['score_details']
        self.assertIn(['Exp', '11,444,046,127,104'], details)
        self.assertEqual([v for k, v in details if k == 'You are'], ['Extremely drunk', 'Able to drink tons'])
        self.assertEqual(p['guild_score']['title'], 'Byron the Blade of the Celestial Harmonies')
        self.assertEqual(p['guild_score']['fields'][:3], [['Guild Level', '101'], ['Luck', '6'], ['GXP', '1,018,472,368']])
        self.assertIn(['Harmony', '90/90(-)'], p['guild_score']['fields'])

    def test_my_score_wins_over_the_lines(self):
        # What 3kdb's score.tin read (has_score) is kept, the lines only fill gaps
        self.auth()
        body = {'name': 'byron', 'has_score': '1', 'level': '150', 'guild': 'Bard', 'guild_level': '102',
                **{f'score_{n}': l for n, l in enumerate(self.SCORE, 1)}}
        self.client.post('/api/characters/', body, format='json')
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual((p['level'], p['guild_level'], p['kills']), (150, '102', 633949))


class ScoreLiveTests(ApiTestBase):
    """apiPostCharacter sends my[score] and score.tin's score_live fields (score_exp and so on)."""

    def test_score_live_fields(self):
        self.auth()
        body = {'name': 'byron', 'has_score': '1', 'level': '142', 'level_title': 'Avatar', 'guild': 'Bard',
                'guild_level': '101', 'kills': '633949', 'deaths': '2636', 'explore': '37073',
                'score_title': 'BBB Byron Brings Bloodbaths to Elevator Shafts (demonic)',
                'score_exp': '11,444,046,127,104', 'score_bank': '149,683,108', 'score_hp': '8000', 'score_hp_max': '7940',
                'score_you_are_hp': 'Extremely drunk', 'score_you_are_gp': 'Able to eat tons', 'score_defense': 'Superb'}
        res = self.client.post('/api/characters/', body, format='json')
        self.assertEqual(res.data['parts'], ['score'])
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual(p['title'], 'BBB Byron Brings Bloodbaths to Elevator Shafts (demonic)')
        d = p['score_details']
        self.assertEqual(d[:2], [['Level', 'Avatar (142)'], ['Guild', 'Bard (101)']])
        self.assertIn(['Kills', '633,949'], d)
        self.assertIn(['Exp', '11,444,046,127,104'], d)
        self.assertIn(['Hps', '8000 / 7940'], d)
        self.assertEqual([v for k, v in d if k == 'You are'], ['Extremely drunk', 'Able to eat tons'])


class ItemLinkTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.rod = models.Item.objects.create(short='The Rod of Lordly Might', slot='Weapon', type='w')
        self.helm = models.Item.objects.create(short='Helmet of Aeonos', slot='Helmet', type='a')
        models.Item.objects.create(short='Ring of Hearts', slot='Ring', description='Red.')
        models.Item.objects.create(short='Ring of Hearts', slot='Ring', description='Blue.')
        c = models.Character.objects.create(name='byron')
        for n, (slot, item) in enumerate([('Wielded', 'The Rod of Lordly Might'), ('Head', 'Helmet of Aeonos (transcendent)'),
                                          ('On fingers', 'Ring of Hearts'), ('Feet', 'Balangool Boots')], 1):
            models.CharacterEquipment.objects.create(character=c, position=n, slot=slot, item=item)
        models.CharacterInventory.objects.create(character=c, position=1, name='the rod of  lordly might', kept=True, state='wielded')

    def test_gear_links_to_items(self):
        p = self.client.get('/api/characters/byron/').data['profile']
        links = [(e['item'], e['item_id'], e['items']) for e in p['equipment']]
        self.assertEqual(links, [
            ('The Rod of Lordly Might', self.rod.id, 1),
            ('Helmet of Aeonos (transcendent)', self.helm.id, 1),  # the (transcendent) is set aside
            ('Ring of Hearts', None, 2),                           # two versions: a list
            ('Balangool Boots', None, 0),                          # not stored yet
        ])
        self.assertEqual((p['inventory'][0]['item_id'], p['inventory'][0]['items']), (self.rod.id, 1))

    def test_name_and_search_lists(self):
        res = self.client.get('/api/item/?name=ring of hearts')
        self.assertEqual(res.data['count'], 2)
        res = self.client.get('/api/item/?search=rod lordly')
        self.assertEqual([i['short'] for i in res.data['results']], ['The Rod of Lordly Might'])

    def test_list_says_where_from(self):
        # No area of its own: the area and monster it was seen with
        mob = models.Monster.objects.create(short='A zombie', parent_area=self.area)
        models.ItemSighting.objects.create(room=self.room, monster=mob, name=self.rod.short, name_key='rod', item=self.rod, times_seen=3)
        row = next(i for i in self.client.get('/api/item/?search=rod').data['results'])
        self.assertEqual((row['area_name'], row['from_name'], row['rooms_seen'], row['times_seen']),
                         (self.room.parent_area.name, 'A zombie', 1, 3))
        self.assertNotIn('description', row)
        # Seen only on the floor
        helm = self.client.get('/api/item/?search=aeonos').data['results'][0]
        self.assertEqual((helm['from_name'], helm['times_seen']), (None, 0))

    def test_item_page(self):
        self.rod.parent_area = self.area
        self.rod.parent_room = self.room
        self.rod.save()
        d = self.client.get(f'/api/item/{self.rod.id}/').data
        self.assertEqual((d['area'], d['room'], d['roomID'], d['monster']), ('Mystic Forest', 'A clearing', 1234, None))
        ring = models.Item.objects.filter(short='Ring of Hearts').first()
        self.assertEqual(len(self.client.get(f'/api/item/{ring.id}/').data['versions']), 1)


class ItemExamineLoreTests(ApiTestBase):
    """apiPostItem: examine's lines (exa_N) and, for bards, lore's (lore_N), from real output."""
    EXA = ['*Rod of Lordly Might (wielded)',
           'You hold within your prayerful hands the fabled artifact known as the Rod of Lordly Might.',
           'The Rod of Lordly Might is fated to you.', 'You are fully attuned to this epic artifact.',
           'You sense this item is not original but rather a clever duplicate.',
           'This weapon is in heightened condition.', "This weapon's classifications: 100 (blunt)",
           'This weapon has extended capabilities.', 'This weapon gains benefits from your mace weapon skill.',
           'This weapon is exceptionally balanced.', 'You must be level 62 to wield this weapon.', 'It looks heavy.']
    LORE = ['You carefully study *Rod of Lordly Might (wielded)...', '--- *Rod of Lordly Might (wielded) ---',
            'Type:       mace', 'Value:      100,000 coins (very expensive!)', '--- Quality ---',
            'Weapon Class breakdown (total: 100):', 'Blunt     : 100', '--- Enhancements ---',
            'Enchantment:  Carries magical enchantment.', 'Hit Bonus:    +50 to attack rolls.',
            '--- Legend ---', 'Thee seeketh enlightenment with the dauntless graces of this remnant of',
            "the et'rnal divinity and the brav'ry of war."]
    GLOVES = ['*Gauntlets of Blood (worn on hands)', 'The lore behind these gloves was that after you put them on, they',
              'would only harden and become useful when wetted with the blood of an', 'The gloves are in pristine condition.',
              'It has a magical glow about it.', '1 edged  1 blunt  1 fire  1 ice', 'It looks light.']

    def lines(self, prefix, lines):
        return {f'{prefix}_{n}': line for n, line in enumerate(lines, 1)}

    def test_weapon_from_examine_and_lore(self):
        self.auth()
        res = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        d = self.client.get(f"/api/item/{res.data['id']}/").data
        self.assertEqual((d['short'], d['type'], d['slot'], d['blunt'], d['weapon_skill'], d['level_required']),
                         ('Rod of Lordly Might', 'w', 'Weapon', 100, 'mace', 62))
        self.assertTrue(d['exceptionally_balanced'])
        self.assertEqual((d['condition'], d['weight'], d['kind'], d['value']),
                         ('heightened', 'It looks heavy.', 'mace', '100,000 coins (very expensive!)'))
        self.assertEqual(d['description'], 'You hold within your prayerful hands the fabled artifact known as the Rod of Lordly Might.')
        self.assertEqual(d['specials'], 'This weapon has extended capabilities.')
        self.assertIn(['Hit Bonus', '+50 to attack rolls.'], d['lore']['enhancements'])
        self.assertTrue(d['lore']['legend'].startswith('Thee seeketh'))

    def test_lore_added_to_a_stored_item(self):
        self.auth()
        first = self.client.post('/api/item/', self.lines('exa', self.EXA), format='json')
        again = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual((first.status_code, again.status_code, first.data['id']), (201, 200, again.data['id']))
        self.assertEqual(models.Item.objects.get().kind, 'mace')

    def test_examine_fills_in_the_lore_only_item(self):
        # A bard's lore of what a monster carried, then the item looted and examined after the kill
        self.auth()
        first = self.client.post('/api/item/', {'short': 'Rod of Lordly Might', **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual(models.Item.objects.get().description, '')
        again = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual(again.data['id'], first.data['id'])
        item = models.Item.objects.get()
        self.assertTrue(item.description.startswith('You hold within'))
        self.assertEqual(item.kind, 'mace')

    def test_armour(self):
        self.auth()
        res = self.client.post('/api/item/', self.lines('exa', self.GLOVES), format='json')
        d = self.client.get(f"/api/item/{res.data['id']}/").data
        self.assertEqual((d['short'], d['type'], d['slot'], d['edged'], d['ice'], d['acid']),
                         ('Gauntlets of Blood', 'a', 'Gloves', 1, 1, None))
        self.assertEqual(d['specials'], 'It has a magical glow about it.')

    def test_eq_name_finds_the_examined_item(self):
        self.auth()
        res = self.client.post('/api/item/', self.lines('exa', self.EXA), format='json')
        c = models.Character.objects.create(name='byron')
        models.CharacterEquipment.objects.create(character=c, position=1, slot='Wielded', item='The Rod of Lordly Might')
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual(p['equipment'][0]['item_id'], res.data['id'])


class LoreNoiseTests(ApiTestBase):
    """Lines that arrive with the lore but aren't part of it (the prompt, a report) are left out."""

    def test_report_after_the_enhancements_is_left_out(self):
        from data import item_parse
        lines = ['You carefully study *Helmet of Aeonos (transcendent) (worn on head)...',
                 '--- *Helmet of Aeonos (transcendent) (worn on head) ---', 'Type:       helmet', 'Value:      worthless',
                 '--- Quality ---', 'Armour Class breakdown (total: 100 / 100 slot max, 100%):', 'Edged     :  10',
                 '--- Enhancements ---', 'Binding:      Binds to you.', 'Hit Bonus:    +50 to attack rolls.',
                 'HP: 24756/7873 Energy: 350/350 G2L: 501024 T:10%', 'Damage Taken: 1,707,897,797', 'XP Gained:      588,633,391,104']
        lore, fields = item_parse.parse_lore(lines)
        self.assertEqual([k for k, v in lore['enhancements']], ['Binding', 'Hit Bonus'])
        self.assertEqual((lore['type'], fields['edged']), ('helmet', 10))

    def test_appraisal_line_is_not_a_special(self):
        from data import item_parse
        out = item_parse.parse_examine(['*Helmet of Aeonos (transcendent) (worn on head)', 'Forged from silver.',
                                        'The helmet is in heightened condition.',
                                        'You need your Appraisal skill raised to see more information.',
                                        "It doesn't look too heavy."])
        self.assertNotIn('specials', out)
        self.assertEqual(out['short'], 'Helmet of Aeonos (transcendent)')


class ExamineWrapTests(ApiTestBase):
    def test_wrapped_name_and_personal_lines(self):
        from data import item_parse
        out = item_parse.parse_examine([
            '*String of Love and Happiness 2.0 [Beaming Pendant: Balangool Armour',
            '(Bright Green Aura)] (worn)', 'A string of love.', 'It has a magical glow about it.',
            'Equip Sets: Simpsons String 2.0 [Max: 1]', 'It appears to be light armour for a player of your level.',
            'Your Eternal instincts sense 1 cord connected to this item.', 'It looks light.'])
        self.assertEqual(out['short'], 'String of Love and Happiness 2.0 [Beaming Pendant: Balangool Armour (Bright Green Aura)]')
        self.assertEqual(out['description'], 'A string of love.')
        self.assertEqual(out['specials'], 'It has a magical glow about it.\nEquip Sets: Simpsons String 2.0 [Max: 1]')

    def test_description_keeps_its_layout(self):
        from data import item_parse
        art = ['*CMC-660 Heavy Combat Suit (worn)', 'A glowing ensignia emits orange light above the Firebat emblem:',
               '                    O', '                    |', '                  __|__', '          O----|  O  |----O',
               '                 \\___/', 'Firebats wear it proudly.', 'It looks very heavy.']
        out = item_parse.parse_examine(art)
        self.assertEqual(out['description'].split('\n'), [
            'A glowing ensignia emits orange light above the Firebat emblem:', '                    O',
            '                    |', '                  __|__', '          O----|  O  |----O', '                 \\___/',
            'Firebats wear it proudly.'])

    def test_repost_puts_the_layout_back(self):
        self.auth()
        flat = models.Item.objects.create(short='Suit', description='The emblem: O | __|__', weight='It looks heavy.')
        res = self.client.post('/api/item/', {'exa_1': 'Suit', 'exa_2': 'The emblem:', 'exa_3': '     O', 'exa_4': '     |',
                                              'exa_5': '   __|__', 'exa_6': 'It looks heavy.'}, format='json')
        self.assertEqual((res.status_code, res.data['id']), (200, flat.id))
        self.assertEqual(models.Item.objects.get(pk=flat.id).description, 'The emblem:\n     O\n     |\n   __|__')


class CutOffNameTests(ApiTestBase):
    def test_eq_cut_off_name_finds_the_item(self):
        item = models.Item.objects.create(short='String of Love and Happiness 2.0 [Beaming Pendant: Balangool Armour (Bright Green Aura)]')
        c = models.Character.objects.create(name='byron')
        models.CharacterEquipment.objects.create(character=c, position=1, slot='Around neck',
                                                 item='String of Love and Happiness 2.0 [Beaming Pendant: Balangool Arm')
        models.CharacterEquipment.objects.create(character=c, position=2, slot='Head', item='Hat')
        p = self.client.get('/api/characters/byron/').data['profile']
        self.assertEqual(p['equipment'][0]['item_id'], item.id)
        self.assertEqual(p['equipment'][1]['items'], 0)  # short names don't match on a prefix


class SpeedoTests(ApiTestBase):
    def test_no_weight_line_and_word_resistances(self):
        from data import item_parse
        out = item_parse.parse_examine([
            '*Purple Speedo {extra-tight} (worn)', "A set of the skimpiest, tightest speedo's you've ever seen. Please",
            "don't wear them.", 'This item is legendary and you cannot possess more than one.',
            'The wizard is in heightened condition.', 'It has a magical glow about it.',
            'This armor provides special defense against melee attacks.', 'This armor has the following resistances:',
            'poor edged, poor blunt, poor fire, poor ice', 'This looks the same as when you put it on.'])
        self.assertEqual((out['short'], out['condition'], out['type']), ('Purple Speedo {extra-tight}', 'heightened', 'a'))
        self.assertTrue(out['legendary'])
        self.assertNotIn('smd', out)
        self.assertEqual(out['specials'], 'It has a magical glow about it.\n'
                                          'This armor provides special defense against melee attacks.\n'
                                          'poor edged, poor blunt, poor fire, poor ice')


class SiteLoginTests(APITestCase):
    """Logging in on the website: a staff account, a session, and the CSRF check on changes."""

    def setUp(self):
        self.staff = User.objects.create_user('byron', password='a-long-test-password', is_staff=True)
        User.objects.create_user('tintin', password='another-long-password')
        self.item = models.Item.objects.create(short='Purple Speedo {extra-tight}', slot='Other', description='Tight.')
        self.copy = models.Item.objects.create(short='Purple Speedo {extra-tight}', slot='Other', description='Tighter.')
        # Like a browser: the CSRF check is on
        self.client = self.client_class(enforce_csrf_checks=True)

    def csrf(self):
        return self.client.get('/api/auth/me/').data['csrf']

    def test_login_edit_delete_logout(self):
        me = self.client.get('/api/auth/me/').data
        self.assertEqual((me['authenticated'], me['is_staff']), (False, False))
        res = self.client.post('/api/auth/login/', {'username': 'byron', 'password': 'a-long-test-password'},
                               format='json', HTTP_X_CSRFTOKEN=self.csrf())
        self.assertEqual((res.status_code, res.data['username'], res.data['is_staff']), (200, 'byron', True))

        token = self.csrf()
        res = self.client.patch(f'/api/item/{self.item.id}/', {'description': 'Fixed by hand.'}, format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(models.Item.objects.get(pk=self.item.id).description, 'Fixed by hand.')

        # A change without the CSRF token is refused
        res = self.client.patch(f'/api/item/{self.item.id}/', {'description': 'Sneaky'}, format='json')
        self.assertEqual(res.status_code, 403)

        res = self.client.delete(f'/api/item/{self.copy.id}/', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 204)

        self.client.post('/api/auth/logout/', format='json', HTTP_X_CSRFTOKEN=token)
        res = self.client.delete(f'/api/item/{self.item.id}/', HTTP_X_CSRFTOKEN=self.csrf())
        self.assertIn(res.status_code, (401, 403))
        self.assertTrue(models.Item.objects.filter(pk=self.item.id).exists())

    def test_wrong_password_and_non_staff_get_the_same_answer(self):
        token = self.csrf()
        wrong = self.client.post('/api/auth/login/', {'username': 'byron', 'password': 'nope'}, format='json', HTTP_X_CSRFTOKEN=token)
        not_staff = self.client.post('/api/auth/login/', {'username': 'tintin', 'password': 'another-long-password'}, format='json', HTTP_X_CSRFTOKEN=token)
        nobody = self.client.post('/api/auth/login/', {'username': 'ghost', 'password': 'x'}, format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual({wrong.status_code, not_staff.status_code, nobody.status_code}, {400})
        self.assertEqual(wrong.data, not_staff.data)
        self.assertFalse(self.client.get('/api/auth/me/').data['authenticated'])

    def test_edit_that_makes_a_duplicate_is_a_400(self):
        self.client.post('/api/auth/login/', {'username': 'byron', 'password': 'a-long-test-password'}, format='json', HTTP_X_CSRFTOKEN=self.csrf())
        res = self.client.patch(f'/api/item/{self.copy.id}/', {'description': 'Tight.'}, format='json', HTTP_X_CSRFTOKEN=self.csrf())
        self.assertEqual(res.status_code, 400)
        self.assertIn(f'#{self.item.id}', res.data['detail'])


class LoginCsrfTests(APITestCase):
    def test_login_without_the_csrf_token_is_refused(self):
        User.objects.create_user('byron', password='a-long-test-password', is_staff=True)
        client = self.client_class(enforce_csrf_checks=True)
        client.get('/api/auth/me/')
        res = client.post('/api/auth/login/', {'username': 'byron', 'password': 'a-long-test-password'}, format='json')
        self.assertEqual(res.status_code, 403)
        self.assertFalse(client.get('/api/auth/me/').data['authenticated'])


class SmdTests(ApiTestBase):
    """SMD is a % from lore. A non-bard's post and a bard's find the same item, the bard's adds the %."""
    EXA = ['*Ring of Hearts (worn on right hand)', 'A heart-shaped ring.', 'The ring is in pristine condition.',
           'This armor provides special defense against melee attacks.', 'It looks very light.']
    LORE = ['You carefully study *Ring of Hearts (worn on right hand)...', '--- *Ring of Hearts (worn on right hand) ---',
            'Type:       ring', 'Value:      common', '--- Enhancements ---',
            'SMD:          +2.1% chance to dodge melee attacks while equipped', 'On Wear:      May trigger special effects when worn.']

    def lines(self, prefix, lines):
        return {f'{prefix}_{n}': line for n, line in enumerate(lines, 1)}

    def test_lore_fills_in_the_percent(self):
        self.auth()
        first = self.client.post('/api/item/', self.lines('exa', self.EXA), format='json')
        self.assertIsNone(self.client.get(f"/api/item/{first.data['id']}/").data['smd'])
        again = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual((again.status_code, again.data['id']), (200, first.data['id']))
        d = self.client.get(f"/api/item/{first.data['id']}/").data
        self.assertEqual(d['smd'], '2.1')
        self.assertIn('This armor provides special defense against melee attacks.', d['specials'])

    def test_staff_can_type_it(self):
        self.user.is_staff = True
        self.user.save()
        self.auth()
        item = models.Item.objects.create(short='A cloak')
        res = self.client.patch(f'/api/item/{item.id}/', {'smd': 3.5}, format='json')
        self.assertEqual((res.status_code, res.data['smd']), (200, '3.5'))


class EditFoundAndLoreTests(ApiTestBase):
    """The site's editor: where an item was found, by name, and its lore."""

    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save()
        self.auth()
        self.item = models.Item.objects.create(short='A rusty axe')
        self.zombie = models.Monster.objects.create(short='A zombie', parent_area=self.area)

    def test_found_by_name(self):
        res = self.client.patch(f'/api/item/{self.item.id}/', {'area_name': 'mystic forest', 'room_vnum': '1234',
                                                               'monster_name': 'A Zombie'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual((res.data['area'], res.data['roomID'], res.data['monster']), ('Mystic Forest', 1234, 'A zombie'))
        res = self.client.patch(f'/api/item/{self.item.id}/', {'room_vnum': '', 'monster_name': ''}, format='json')
        self.assertEqual((res.data['roomID'], res.data['monster'], res.data['area']), (None, None, 'Mystic Forest'))

    def test_unknown_names_are_refused(self):
        res = self.client.patch(f'/api/item/{self.item.id}/', {'area_name': 'Atlantis', 'room_vnum': '99'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('area_name', res.data)
        self.assertIn('room_vnum', res.data)

    def test_several_monsters_need_a_number(self):
        other = models.Monster.objects.create(short='A zombie', description='On fire.', parent_area=self.area)
        res = self.client.patch(f'/api/item/{self.item.id}/', {'monster_name': 'A zombie'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn(f'#{other.id}', str(res.data['monster_name']))
        res = self.client.patch(f'/api/item/{self.item.id}/', {'monster_name': f'#{other.id}'}, format='json')
        self.assertEqual((res.status_code, res.data['parent_monster']), (200, other.id))

    def test_lore(self):
        lore = {'type': 'mace', 'value': 'cheap', 'quality': ['It is fine.'], 'breakdown': [['Blunt', '100']],
                'enhancements': [['Hit Bonus', '+50 to attack rolls.']], 'legend': 'Once upon a time.'}
        res = self.client.patch(f'/api/item/{self.item.id}/', {'lore': lore}, format='json')
        self.assertEqual((res.status_code, res.data['lore']), (200, lore))


class LoreFieldTests(ApiTestBase):
    """Lore's quality notes and enhancements become fields of their own."""
    LORE = ['You carefully study *Helmet of Aeonos (transcendent) (worn on head)...',
            '--- *Helmet of Aeonos (transcendent) (worn on head) ---', 'Type:       helmet', 'Value:      1,800 coins (notable)',
            '--- Quality ---', 'Armour Class breakdown (total: 100 / 150 slot max, 66%):', 'Edged     :  10',
            'SMD       : +2.1% chance to dodge melee attacks while equipped', 'This armor offers trivial protection.',
            'Compared to other armors of this type, this one is weak.', '--- Enhancements ---',
            'Binding:      Binds to its wearer when equipped.', 'Composition:  metal, silver, celestial, glass',
            'Durability:   notably durable (+45%)', 'Uniqueness:   This item cannot be duplicated.',
            'Stat Adj:     +12 int, +12 wis, +12 wis', 'Skill Adj:    +1 block', 'Hit Bonus:    +50 to attack rolls.',
            'Enchantment:  Carries magical enchantment.']
    EXA = ['*Helmet of Aeonos (transcendent) (worn on head)', 'A shining helmet.', 'The helmet is in heightened condition.',
           "It doesn't look too heavy."]

    def lines(self, prefix, lines):
        return {f'{prefix}_{n}': line for n, line in enumerate(lines, 1)}

    def test_fields(self):
        self.auth()
        res = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        d = self.client.get(f"/api/item/{res.data['id']}/").data
        self.assertEqual((d['ac_total'], d['ac_slot_max'], d['smd'], d['hit_bonus']), (100, 150, '2.1', 50))
        self.assertEqual((d['value_coins'], d['value_tier'], d['durability_tier'], d['durability_pct']), (1800, 'notable', 'notably durable', 45))
        self.assertEqual((d['protection_tier'], d['compared_tier'], d['composition']), ('trivial', 'weak', 'metal, silver, celestial, glass'))
        self.assertTrue(d['enchanted'] and d['cannot_duplicate'] and d['bind_on_equip'])
        # A stat that's there twice counts twice
        self.assertEqual((d['stats_int'], d['stats_wis'], d['stat_adj']), (12, 24, '+12 int, +12 wis, +12 wis'))

    def test_non_bard_then_bard_is_one_item(self):
        self.auth()
        first = self.client.post('/api/item/', self.lines('exa', self.EXA), format='json')
        again = self.client.post('/api/item/', {**self.lines('exa', self.EXA), **self.lines('lore', self.LORE)}, format='json')
        self.assertEqual((first.data['id'], again.status_code), (again.data['id'], 200))
        item = models.Item.objects.get()
        self.assertEqual((item.stats_wis, item.hit_bonus, item.enchanted), (24, 50, True))


class IndentMarkerTests(ApiTestBase):
    def test_marker_becomes_spaces(self):
        from data import item_parse
        out = item_parse.parse_examine(['*Suit (worn)', 'The emblem:', '~I26~O', '~I18~O----|  O  |----O', 'It looks heavy.'])
        self.assertEqual(out['description'], 'The emblem:\n' + ' ' * 26 + 'O\n' + ' ' * 18 + 'O----|  O  |----O')


class BenchTests(ApiTestBase):
    """The crafting bench: who holds what a recipe needs, at the quality asked for."""

    def setUp(self):
        super().setUp()
        from django.core.management import call_command
        call_command('load_recipes', stdout=__import__('io').StringIO())
        self.recipe = models.Recipe.objects.get(kind='gem', name='Minor Might')
        for name in ('aquamarine', 'aquamarine dust', 'fragment of light'):
            models.Crafting_Component.objects.get_or_create(component_name=name, defaults={'min_level': 1, 'max_level': 10})

    def put(self, char, comp, quality, qty):
        models.Crafting_Satchel.objects.create(character=char, component=models.Crafting_Component.objects.get(component_name=comp),
                                               component_quality=quality, quantity=qty)

    def test_recipes_loaded(self):
        self.assertEqual(models.Recipe.objects.filter(kind='gem').count(), 173)
        self.assertEqual(models.Recipe.objects.filter(kind='blacksmith').count(), 285)
        self.assertEqual([i.name for i in self.recipe.ingredients.all()], ['Aquamarine', 'Aquamarine Dust', 'Fragment of Light'])
        res = self.client.get('/api/recipes/?kind=gem&search=might&level=3')
        self.assertIn('Minor Might', [r['name'] for r in res.data['results']])

    def test_who_can_make_it(self):
        for comp in ('aquamarine', 'aquamarine dust', 'fragment of light'):
            self.put('byron', comp, 'legendary', 1)
        self.put('toren', 'aquamarine', 'legendary', 3)
        self.put('toren', 'aquamarine dust', 'superior', 2)
        res = self.client.get(f'/api/bench/{self.recipe.id}/?quality=legendary')
        self.assertEqual(res.data['makers'], ['byron'])
        self.assertEqual(res.data['short']['toren'], ['Aquamarine Dust', 'Fragment of Light'])
        aqua = res.data['ingredients'][0]
        self.assertEqual((aqua['by_character']['toren']['usable'], aqua['total_usable']), (3, 4))

    def test_or_better(self):
        self.put('toren', 'aquamarine dust', 'legendary', 1)
        exact = self.client.get(f'/api/bench/{self.recipe.id}/?quality=superior').data
        better = self.client.get(f'/api/bench/{self.recipe.id}/?quality=superior&or_better=1').data
        self.assertEqual(exact['ingredients'][1]['by_character']['toren']['usable'], 0)
        self.assertEqual(better['ingredients'][1]['by_character']['toren']['usable'], 1)
        self.assertEqual(better['counts_as'], ['legendary', 'superior'])

    def test_any_gem_is_named_not_counted(self):
        spear = models.Recipe.objects.get(kind='blacksmith', name='2-Handed Iron Spear')
        self.assertEqual([(i.quantity, i.component) for i in spear.ingredients.all()],
                         [(5, 'iron bar'), (1, 'aquamarine dust'), (3, 'bronze shards'), (2, 'fragment of rejuvenation'), (1, 'minor gem')])
        res = self.client.get(f'/api/bench/{spear.id}/').data
        self.assertTrue(res['ingredients'][-1]['any_gem'])
        self.assertNotIn('by_character', res['ingredients'][-1])

    def test_bad_quality(self):
        self.assertEqual(self.client.get(f'/api/bench/{self.recipe.id}/?quality=shiny').status_code, 400)


class MapImportTests(ApiTestBase):
    """3kdb's TinTin map file becomes rooms, exits and areas."""
    MAP = [
        'C 99999\n',
        'R {1}{0}{<278>}{The Center of Town (n,e)}{<278>-+-<088>}{The center of Pinnacle. }{Pinnacle}{cot}{}{{mobs} {Cancer}}{1.000}{1}\n',
        'E {2}{n}{n}{1}{0}{}{1.000}{}{0.00}\n',
        'E {3}{e}{e}{2}{0}{}{1.000}{}{0.00}\n',
        'R {2}{0}{}{-= Big Top =-}{ }{-=\\x7D Big Top \\x7B=- A circus. }{Pinnacle}{}{}{}{1.000}{1}\n',
        'E {1}{s}{s}{4}{0}{}{1.000}{}{0.00}\n',
        'R {3}{0}{}{A road}{ }{Dust. }{Elsewhere}{}{}{}{1.000}{1}\n',
        'R {4}{0}{<118>}{}{ }{}{}{}{}{}{1.000}{}\n',
    ]

    def test_load(self):
        from data import map_import
        map_import.load(self.MAP, log=lambda *a: None)
        self.assertEqual(models.Room.objects.exclude(roomID=1234).count(), 3)
        cot = models.Room.objects.get(roomID=1)
        self.assertEqual((cot.parent_area.name, cot.room_note, cot.room_symbol, cot.room_data, cot.room_exits),
                         ('Pinnacle', 'cot', '-+-', '{mobs} {Cancer}', 'n,e'))
        self.assertEqual(cot.room_color, '<278>')
        self.assertEqual(models.Room.objects.get(roomID=2).room_long, '-=} Big Top {=- A circus.')
        self.assertEqual(models.Area.objects.get(name='Pinnacle').room_count, 2)
        page = self.client.get('/api/room/vnum/1/').data
        self.assertEqual([(e['name'], e['to_vnum'], e['to_area']) for e in page['exits']],
                         [('n', 2, 'Pinnacle'), ('e', 3, 'Elsewhere')])
        area = models.Area.objects.get(name='Pinnacle')
        m = self.client.get(f'/api/area/{area.id}/map/').data
        self.assertEqual([r['vnum'] for r in m['rooms']], [1, 2])
        self.assertEqual([(e['from'], e['to'], e['out']) for e in m['exits']], [(1, 2, False), (1, 3, True), (2, 1, False)])
        # Loading again updates rather than adding
        map_import.load(self.MAP, log=lambda *a: None)
        self.assertEqual((models.Room.objects.exclude(roomID=1234).count(), models.RoomExit.objects.count()), (3, 3))
        self.assertEqual(self.client.get('/api/room/vnum/99/').status_code, 404)


class ItemSightingTests(ApiTestBase):
    """Names of items seen in a room (the floor, or carried by a monster there) are sightings."""

    def post(self, **data):
        self.auth()
        return self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', **data}, format='json')

    def test_floor_item_is_a_sighting(self):
        self.assertEqual(self.post(short='A turkey feather', type='i').status_code, 201)
        self.assertEqual(self.post(short='a turkey feather', type='i').status_code, 200)
        self.assertEqual(models.Item.objects.count(), 0)
        seen = models.ItemSighting.objects.get()
        self.assertEqual((seen.name, seen.times_seen, seen.monster_id, seen.item_id), ('A turkey feather', 2, None, None))
        page = self.client.get('/api/room/vnum/1234/').data
        self.assertEqual([(i['name'], i['times_seen']) for i in page['items']], [('A turkey feather', 2)])
        m = self.client.get(f'/api/area/{self.area.id}/map/').data
        self.assertEqual(m['seen'], {'1234': {'monsters': 0, 'items': 1}})

    def test_carried_and_linked_once_examined(self):
        self.auth()
        self.client.post('/api/monster/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A slim turkey',
                                           'description': 'Scrawny.'}, format='json')
        self.post(short='A wishbone', type='o', monster_short='A slim turkey')
        page = self.client.get('/api/room/vnum/1234/').data
        self.assertEqual(page['items'], [])
        self.assertEqual([(m['short'], [c['name'] for c in m['carries']]) for m in page['monsters']],
                         [('A slim turkey', ['A wishbone'])])
        # Examined later: the sighting points at it, and the item lists where it was seen
        res = self.client.post('/api/item/', {'short': 'Wishbone', 'description': 'A small bone.'}, format='json')
        self.assertEqual(models.ItemSighting.objects.get().item_id, res.data['id'])
        seen = self.client.get(f"/api/item/{res.data['id']}/").data['seen']
        self.assertEqual([(s['roomID'], s['monster']) for s in seen], [(1234, 'A slim turkey')])
        # And a new sighting of it links straight away
        self.post(short='A wishbone', type='o')
        self.assertEqual(models.ItemSighting.objects.filter(monster=None).get().item_id, res.data['id'])


class MageGuildScoreTests(ApiTestBase):
    def test_mage_border_is_not_the_title(self):
        from data import character_parse
        gs = character_parse.parse_guild_score([
            '==========----------==========**********==========----------==========',
            '  Oscar Mystic Visionary of the Tyrian Vines level 167',
            '  Total GXP : 148914557       GXP to next level: 10722613   Perc: 39%',
            '==========----------==========**********==========----------==========',
        ])
        self.assertEqual(gs['title'], 'Oscar Mystic Visionary of the Tyrian Vines level 167')


class ApostropheComponentTests(ApiTestBase):
    def test_apostrophe_either_way(self):
        self.auth()
        self.client.post('/api/crafting_components/', {'component_name': "Cancer's Tears", 'min_level': 40, 'max_level': 50}, format='json')
        self.assertEqual(models.Crafting_Component.objects.get().component_name, 'cancers tears')
        for sent in ("Cancer's Tears", 'cancers tears'):
            entry = json.dumps({'character': 'oscar', 'component': sent, 'component_quality': 'good', 'quantity': 3})
            res = self.client.post('/api/satchel/', [entry], format='json')
            self.assertEqual(res.data.get('skipped', []), [], res.data)


class MskillsTests(ApiTestBase):
    def test_tree(self):
        from data import character_parse
        out = character_parse.parse_mskills([
            ' ******************************************************',
            ' **               Available Skills                   **',
            '      You have 16 of 104 points left to spend.',
            '  Adventuring       : ',
            '    Auction           : 0/5',
            '    Packing           : ',
            '      Carrying          : 5/5',
            '    Perception        : 3/4',
            '  Combat            : ',
            '    Armor             : ',
            '      Light             : 1/1',
            '        Medium            : 1/1',
        ])
        self.assertEqual((out['points_left'], out['points_total']), (16, 104))
        self.assertEqual([(s['path'], s['have'], s['max']) for s in out['skills']], [
            ('Adventuring/Auction', 0, 5), ('Adventuring/Packing/Carrying', 5, 5), ('Adventuring/Perception', 3, 4),
            ('Combat/Armor/Light', 1, 1), ('Combat/Armor/Medium', 1, 1)])


class GuildScreensTests(ApiTestBase):
    def test_split(self):
        from data import character_parse
        out = character_parse.guild_screens(['~Sgs~', '== Martyr ==', '  HP [1/2]', '', '~Sgs2~', 'Best Kill : x', '~Sgs5~'])
        self.assertEqual(out, [{'name': 'gs', 'lines': ['== Martyr ==', '  HP [1/2]']},
                               {'name': 'gs2', 'lines': ['Best Kill : x']}])
        self.assertEqual(character_parse.guild_screens(['--=--=', '-= Bard =-'])[0]['name'], 'gs')


class HpBarTests(ApiTestBase):
    def test_sii_bar_is_left_out(self):
        from data import character_parse
        out = character_parse.guild_screens([
            '~Sgs~', 'Host form      : Human            Millendium     : None',
            'HP:1182/1182 0.00 (Off) SP:862/862 FO:711/711 ', 'GL:11.29 Brood:0 CON:8559/8559 0',
            'Bst: 4 (.) SH: Off BR: 3 Roots: 3 PE: 2 EN:None', '~Sgs2~', 'Current form : Human',
            'HP: 10703/10652  Energy: 285/285  G2L: 131063  '])
        self.assertEqual(out, [{'name': 'gs', 'lines': ['Host form      : Human            Millendium     : None']},
                               {'name': 'gs2', 'lines': ['Current form : Human']}])


class NoiseTests(ApiTestBase):
    def test_ticks_left_out(self):
        from data import character_parse
        out = character_parse.guild_screens(['~Sgs~', 'Piety: (100%)', 'You are already full of life.',
                                             'You are full of spiritual energy.', "The computer chirps 'Weapons.... online'   "])
        self.assertEqual(out, [{'name': 'gs', 'lines': ['Piety: (100%)']}])


class PagerTests(ApiTestBase):
    def test_more_prompt_taken_off(self):
        from data import character_parse
        out = character_parse.parse_mskills([
            '  Adventuring       : ', '    Sharpness         : 0/3',
            'More: 0-19(82) : [q,b,<cr>]     Spirituality      : 0/3',
            '  Combat            : ', '    Proficiency       : ',
            'More: 20-39(82) [q,b,<cr>]       Critical hit      : 0/5'])
        self.assertEqual([s['path'] for s in out['skills']],
                         ['Adventuring/Sharpness', 'Adventuring/Spirituality', 'Combat/Proficiency/Critical hit'])
        self.assertEqual(out['lines'][2], '    Spirituality      : 0/3')


class MonsterLoreTests(ApiTestBase):
    def test_lore_kept(self):
        self.auth()
        lines = ['--- An undead turkey shuffling around ---', 'Race:       None', 'Threat:     trivial',
                 'Alignment:  neutral', 'Condition:  unharmed (~100% health)', 'Inventory:  A Nasty Turkey Waddle',
                 '--- Enhancements ---', 'Damage:       blunt', 'Spellcaster:  Casts ice spells.',
                 'Resists:      fear, peace, snare, stun']
        res = self.client.post('/api/monster/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'An undead turkey',
                                                 'description': 'Undead.', **{f'lore_{n}': l for n, l in enumerate(lines, 1)}},
                               format='json')
        page = self.client.get(f"/api/monster/{res.data['id']}/").data
        lore = page['lore']
        self.assertEqual((lore['race'], lore['threat'], lore['alignment']), ('None', 'trivial', 'neutral'))
        self.assertEqual(lore['enhancements'][2], ['Resists', 'fear, peace, snare, stun'])
        self.assertNotIn('condition', lore)
        self.assertFalse(any(l.startswith('Condition') for l in lore['lines']))
        self.assertEqual(page['area'], 'Mystic Forest')


class CarriedLoreTests(ApiTestBase):
    LORE = ['--- A Nasty Turkey Waddle ---', 'Value:      750 coins (common)', '--- Enhancements ---', 'Composition:  skin']

    def post(self, **data):
        self.auth()
        return self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', **data,
                                               **{f'lore_{n}': l for n, l in enumerate(self.LORE, 1)}}, format='json')

    def test_lore_only_creates_then_fills_in(self):
        first = self.post(short='A Nasty Turkey Waddle')
        self.assertEqual(first.status_code, 201)
        item = models.Item.objects.get()
        self.assertEqual((item.value_coins, item.composition), (750, 'skin'))
        # The same lore again goes to the item already stored, no second copy
        self.post(short='a nasty turkey waddle')
        self.assertEqual(models.Item.objects.count(), 1)


class SightingCountTests(ApiTestBase):
    def test_count_taken_off(self):
        self.auth()
        self.client.post('/api/item/', {'roomID': '1234', 'short': 'A Nasty Turkey Waddle {2}', 'type': 'o'}, format='json')
        self.client.post('/api/item/', {'roomID': '1234', 'short': 'A Nasty Turkey Waddle [3]', 'type': 'o'}, format='json')
        seen = models.ItemSighting.objects.get()
        self.assertEqual((seen.name, seen.times_seen), ('A Nasty Turkey Waddle', 2))


class MonsterListTests(ApiTestBase):
    def test_list_has_area_and_threat(self):
        models.Monster.objects.create(short='A fat turkey', parent_area=self.area, lore={'threat': 'trivial'})
        res = self.client.get(f'/api/monster/?search=fat&area={self.area.id}').data['results']
        self.assertEqual([(m['short'], m['area_name'], m['threat']) for m in res], [('A fat turkey', 'Mystic Forest', 'trivial')])


class TalksToYouTests(ApiTestBase):
    def test_not_an_item(self):
        self.auth()
        res = self.client.post('/api/item/', {'roomID': '1234', 'short': 'The HolyScythe cools slightly in your grip.',
                                              'monster_short': 'x'}, format='json')
        self.assertEqual(res.data['status'], 'ignored')
        self.assertEqual(models.ItemSighting.objects.count(), 0)


class MonsterLoreSeenTests(ApiTestBase):
    def post(self, damage, aggressive=False):
        self.auth()
        lines = ['--- A fat turkey ---', 'Race:       None', 'Threat:     trivial', 'Fighting:   Cable']
        if aggressive:
            lines.append('Aggressive: attacks on sight')
        lines += ['--- Enhancements ---', f'Damage:       {damage}']
        return self.client.post('/api/monster/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A fat turkey',
                                                  'description': 'Fat.', **{f'lore_{n}': l for n, l in enumerate(lines, 1)}},
                                format='json')

    def test_every_value_kept(self):
        self.post('fire')
        res = self.post('edged', aggressive=True)
        lore = models.Monster.objects.get(pk=res.data['id']).lore
        self.assertEqual(lore['seen']['enh:Damage'], ['fire', 'edged'])
        self.assertEqual(lore['seen']['aggressive'], ['attacks on sight'])
        self.assertEqual(lore['lored'], 2)
        self.assertNotIn('fighting', lore['seen'])


class ThoughtWaveTests(ApiTestBase):
    LINES = ['This None has God-Like knowledge and power.', 'This None attacks with Immortal accuracy and power.',
             'This None is most destructive in Edged damage.', 'This None will anticipate every blow.',
             'This None can withstand the Fury of the Gods.', 'This None is best defended against Blunt.',
             'This None is most susceptible to Mind.']

    def post(self, edged):
        self.auth()
        ac = {'tw_ac_Edged': edged, 'tw_ac_Blunt': 7, 'tw_ac_Mind': 5}
        return self.client.post('/api/monster/', {'parent_area': 'Mystic Forest', 'short': 'A fat turkey', **ac,
                                                  **{f'tw_{n}': l for n, l in enumerate(self.LINES, 1)}}, format='json')

    def test_kept_on_the_monster(self):
        self.assertEqual(self.post(7).status_code, 404)
        mob = models.Monster.objects.create(short='A fat turkey', parent_area=self.area, description='Fat.')
        self.post(7)
        self.post(8)
        ev = models.Monster.objects.get(pk=mob.pk).evaluation
        self.assertEqual((ev['best'], ev['weakest'], ev['withstand']), ('Blunt', 'Mind', 'can withstand the Fury of the Gods'))
        self.assertEqual(ev['offense'][0], 'has God-Like knowledge and power')
        self.assertEqual((ev['ac']['Edged'], ev['ac_seen']['Edged'], ev['waves']), (8, [7, 8], 2))
        self.assertEqual(models.Monster.objects.count(), 1)
        self.assertEqual(models.MonsterSighting.objects.count(), 0)


class PsychicImpressionTests(ApiTestBase):
    # Psyron's [pi cancer, as 3kdb sends it: the -- borders off, the === lines and title left out
    CANCER = ['Average Offensive Assault Risk ==============-----------', 'Optimum Melee Assault Risk Per Swing:',
              'Jagged    ===========--------------', 'Smooth    =========----------------',
              'Burning   =========----------------', 'Defensive Capabilities:',
              'Jagged    |----     Smooth    |----     Burning   <----',
              'Frigid    <----     Melting   <----     Energized |----',
              'Mental    <----     Magical   <----     Putrid    <----', 'Glowing   |----',
              'Basic attributes: Neutral', 'Advanced attributes: Spells/Specials', 'Special Attacks: 1',
              'Special Attributes: Fearless', 'Overall Assessment Rating: 1926.28']

    def post(self, lines):
        self.auth()
        return self.client.post('/api/monster/', {'parent_area': 'Mystic Forest', 'short': 'Cancer the tradesman',
                                                  **{f'pi_{n}': l for n, l in enumerate(lines, 1)}}, format='json')

    def test_parsed(self):
        from data import item_parse
        pi = item_parse.parse_psychic_impression(self.CANCER)
        self.assertEqual(pi['offense'], {'filled': 14, 'of': 25})
        self.assertEqual(pi['melee']['Jagged'], {'filled': 11, 'of': 25})
        self.assertEqual(len(pi['defense']), 10)
        self.assertEqual((pi['defense']['Jagged'], pi['defense']['Burning'], pi['defense']['Glowing']), ('|----', '<----', '|----'))
        self.assertEqual(pi['attributes']['Basic attributes'], 'Neutral')
        self.assertEqual(pi['attributes']['Special Attacks'], '1')
        self.assertEqual(pi['rating'], '1926.28')

    def test_no_melee_and_odd_rating(self):
        # Jenna: an empty offence bar, no melee lines. Cur: a rating that isn't a number
        from data import item_parse
        pi = item_parse.parse_psychic_impression([
            'Average Offensive Assault Risk -------------------------', 'Optimum Melee Assault Risk Per Swing:',
            'Jagged    -------------------------', 'Defensive Capabilities:', 'Jagged    --|--     Smooth    -|---',
            'Overall Assessment Rating: holy shit'])
        self.assertEqual(pi['offense'], {'filled': 0, 'of': 25})
        self.assertEqual(pi['melee'], {'Jagged': {'filled': 0, 'of': 25}})
        self.assertEqual(pi['defense'], {'Jagged': '--|--', 'Smooth': '-|---'})
        self.assertEqual(pi['rating'], 'holy shit')

    def test_specials_and_off_the_scale(self):
        # Sylth's special attack lines, and A Gardener's bars and defences off the end of the scale
        from data import item_parse
        pi = item_parse.parse_psychic_impression([
            'Average Offensive Assault Risk =========================*', 'Optimum Melee Assault Risk Per Swing:',
            'Putrid    =========================*', 'Defensive Capabilities:',
            'Jagged    ---->     Smooth    ---->     Burning   ---->', 'Basic attributes: Wanders  Neutral',
            'Special Attacks: 1', '1 Putrid        ===----------------------',
            'Immunities: Stun  Life Drain', 'Overall Assessment Rating: holy shit'])
        self.assertEqual(pi['offense'], {'filled': 25, 'of': 25, 'over': True, 'stars': 1})
        self.assertEqual(pi['melee']['Putrid'], {'filled': 25, 'of': 25, 'over': True, 'stars': 1})
        self.assertEqual(pi['defense']['Burning'], '---->')
        self.assertEqual(pi['specials'], [{'n': 1, 'kind': 'Putrid', 'risk': {'filled': 3, 'of': 25}}])
        self.assertEqual(pi['attributes']['Immunities'], 'Stun Life Drain')
        self.assertEqual(pi['attributes']['Basic attributes'], 'Wanders Neutral')

    def test_past_the_scale(self):
        # Lost Soul: a bar running into *****, every defence *****, and the immunities line joined back up
        from data import item_parse
        pi = item_parse.parse_psychic_impression([
            'Average Offensive Assault Risk ==============================*****',
            'Optimum Melee Assault Risk Per Swing:', 'Mental    =============================*',
            'Defensive Capabilities:', 'Jagged    *****     Smooth    *****     Burning   *****',
            'Glowing   *****', 'Advanced attributes: Spells/Specials  Critical Hits', 'Special Attacks: 2',
            '1 Mental        =============================*', '2 Magical       =============================*',
            'Special Defenses: Can Block',
            'Damage Immunities: Jagged Smooth Burning Frigid Melting Energized Mental Magical Putrid Glowing',
            'Overall Assessment Rating: holy shit'])
        self.assertEqual(pi['offense'], {'filled': 30, 'of': 30, 'over': True, 'stars': 5})
        self.assertEqual(pi['melee']['Mental'], {'filled': 29, 'of': 29, 'over': True, 'stars': 1})
        self.assertEqual(pi['defense'], {'Jagged': '*****', 'Smooth': '*****', 'Burning': '*****', 'Glowing': '*****'})
        self.assertEqual([sp['kind'] for sp in pi['specials']], ['Mental', 'Magical'])
        self.assertTrue(pi['attributes']['Damage Immunities'].endswith('Putrid Glowing'))

    def test_kept_on_the_monster(self):
        self.assertEqual(self.post(self.CANCER).status_code, 404)
        mob = models.Monster.objects.create(short='Cancer the tradesman', parent_area=self.area, description='A man.')
        self.post(self.CANCER)
        self.post(self.CANCER[:-1] + ['Overall Assessment Rating: 1930.00'])
        pi = models.Monster.objects.get(pk=mob.pk).impression
        self.assertEqual((pi['rating'], pi['ratings_seen'], pi['impressions']), ('1930.00', ['1926.28', '1930.00'], 2))
        self.assertEqual(models.Monster.objects.count(), 1)
        self.assertEqual(models.MonsterSighting.objects.count(), 0)
        page = self.client.get(f'/api/monster/{mob.pk}/').data
        self.assertEqual(page['impression']['defense']['Burning'], '<----')


class BioScanTests(ApiTestBase):
    # Martyr's genscan gardener, as 3kdb sends it
    GARDENER = ['[Bio Scanner: A Gardener               ]', '[Overall:   470][ATK:   490][DEF:   442]',
                '[Accuracy:  90%][     Toxin][Disruptive]', '[Comp Bonus:     UltraMax     ]',
                '[Damage Bonus:   Max          ]', '[Of Enemies Scanned:   Top 10%]', '[Anomalies]',
                '[Fear: Y ] [Peace: Y ] [Slow: Y ]', '[Stun: Y ] [Alignment: Neut ]', '[HitAround: N ] [Specials: N ]',
                '[Hunts: N ] [Wanders: Y ]', '[NoWimpy: N ] [NoQuit: N ]', '[Prop Comp Bonus:     UltraMax     ]']

    def post(self, lines):
        self.auth()
        return self.client.post('/api/monster/', {'parent_area': 'Mystic Forest', 'short': 'A Gardener',
                                                  **{f'gs_{n}': l for n, l in enumerate(lines, 1)}}, format='json')

    def test_parsed(self):
        from data import item_parse
        gs = item_parse.parse_bio_scan(self.GARDENER)
        f = gs['fields']
        self.assertEqual(gs['name'], 'A Gardener')
        self.assertEqual((f['Overall'], f['ATK'], f['DEF'], f['Accuracy']), (470, 490, 442, '90%'))
        self.assertEqual(gs['damage'], ['Toxin', 'Disruptive'])
        self.assertEqual((f['Comp Bonus'], f['Of Enemies Scanned'], f['Prop Comp Bonus']), ('UltraMax', 'Top 10%', 'UltraMax'))
        self.assertEqual((f['Fear'], f['HitAround'], f['Wanders'], f['Alignment']), (True, False, True, 'Neut'))
        self.assertNotIn('Anomalies', f)

    def test_kept_on_the_monster(self):
        self.assertEqual(self.post(self.GARDENER).status_code, 404)
        mob = models.Monster.objects.create(short='A Gardener', parent_area=self.area, description='A gardener.')
        self.post(self.GARDENER)
        self.post([self.GARDENER[0], '[Overall:   471][ATK:   490][DEF:   444]'] + self.GARDENER[2:])
        gs = models.Monster.objects.get(pk=mob.pk).scan
        self.assertEqual((gs['fields']['Overall'], gs['overall_seen'], gs['scans']), (471, [470, 471], 2))
        self.assertEqual(models.MonsterSighting.objects.count(), 0)
        self.assertEqual(self.client.get(f'/api/monster/{mob.pk}/').data['scan']['damage'], ['Toxin', 'Disruptive'])


class EternalScreensTests(ApiTestBase):
    def test_eternal_screens(self):
        from data import character_parse
        out = character_parse.guild_screens([
            '~Sgs~', 'Knight Score', '~Segs~', '! Guild Level : 11   Title : Eternal !',
            '~Setrain~', '  Continuity   :   0/ 10 (50,000)', '~Sehp~', 'HP: 2068/2064  Energy: 75/75  G2L: 20242  '])
        self.assertEqual([s['name'] for s in out], ['gs', 'egs', 'etrain', 'ehp'])
        self.assertEqual(out[3]['lines'], ['HP: 2068/2064  Energy: 75/75  G2L: 20242'])

    def test_not_eternal(self):
        from data import character_parse
        out = character_parse.guild_screens(['~Sgs~', 'Bard', '~Segs~', "There is no reason to '(gs' here.", '~Sehp~',
                                             "There is no reason to '(hp' here."])
        self.assertEqual([s['name'] for s in out], ['gs'])


class RoomNounTests(ApiTestBase):
    def post(self, **extra):
        self.auth()
        return self.client.post('/api/room/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'room_short': 'A clearing',
                                               **extra}, format='json')

    def test_nouns_and_revealed(self):
        self.post(noun_1='statue', noun_1_look_1='A statue of a man.', noun_1_look_2='It looks old.',
                  noun_1_search_1='You find a small key!', noun_2='sign', noun_2_look_1='It says: keep out.',
                  revealed_1='A small key {2}')
        details = models.Room.objects.get(roomID=1234).room_details
        self.assertEqual(details['nouns']['statue'], {'look': 'A statue of a man.\nIt looks old.', 'search': 'You find a small key!'})
        self.assertEqual(details['nouns']['sign'], {'look': 'It says: keep out.'})
        self.assertEqual(details['revealed'], ['A small key'])
        # Looking again replaces that noun, keeps the others and the revealed list
        self.post(noun_1='statue', noun_1_look_1='A statue, now broken.')
        details = models.Room.objects.get(roomID=1234).room_details
        self.assertEqual(details['nouns']['statue'], {'look': 'A statue, now broken.'})
        self.assertIn('sign', details['nouns'])
        self.assertEqual(details['revealed'], ['A small key'])
        page = self.client.get('/api/room/vnum/1234/').data
        self.assertEqual(page['room_details']['revealed'], ['A small key'])


class AreaSummaryTests(ApiTestBase):
    def test_summary(self):
        self.auth()
        self.client.post('/api/monster/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A fat turkey',
                                           'description': 'Fat.'}, format='json')
        self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A waddle',
                                        'monster_short': 'A fat turkey'}, format='json')
        self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A waddle {2}'}, format='json')
        self.client.post('/api/room/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'noun_1': 'statue',
                                        'noun_1_look_1': 'Old.', 'revealed_1': 'A key'}, format='json')
        s = self.client.get(f'/api/area/{self.area.id}/summary/').data
        self.assertEqual([m['short'] for m in s['monsters']], ['A fat turkey'])
        waddle = s['items'][0]
        self.assertEqual((waddle['name'], waddle['times_seen'], waddle['rooms'], waddle['carried_by'], waddle['on_floor']),
                         ('A waddle', 2, 1, ['A fat turkey'], True))
        self.assertEqual({k: v for k, v in s['rooms'][0].items() if k != 'last_seen'},
                         {'vnum': 1234, 'short': 'A clearing', 'monsters': 1, 'items': 2, 'nouns': 1})
        self.assertEqual(s['revealed'], [{'name': 'A key', 'vnum': 1234, 'room': 'A clearing'}])
        listed = self.client.get('/api/area/?counts=1&search=mystic').data['results'][0]
        self.assertEqual((listed['monsters'], listed['rooms_seen']), (1, 1))

    def test_monster_numbers(self):
        mob = models.Monster.objects.create(short='A fat turkey', parent_area=self.area, description='Fat.')
        for coins, dealt, cls in ((10, 900, 500), (30, 1100, 700)):
            models.MonsterFight.objects.create(monster=mob, coins=coins, damage_dealt=dealt, monster_class=cls, xp=100, rounds=3)
        models.ItemSighting.objects.create(room=self.room, monster=mob, name='A waddle', name_key='waddle')
        self.auth()
        # The game answering a command isn't an item
        res = self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'monster_short': 'A fat turkey',
                                              'short': 'Hmm... There does not appear to be a corpse here'}, format='json')
        self.assertEqual(res.data['status'], 'ignored')
        # Nor is money on the floor
        res = self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest', 'short': 'A small pile of gold coins'},
                               format='json')
        self.assertEqual(res.data['status'], 'ignored')
        # Nor what's left of an item that's gone, seen on the floor or examined and lored
        res = self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest',
                                              'short': 'The ghostly remnant of a powerful artifact'}, format='json')
        self.assertEqual(res.data['status'], 'ignored')
        n = models.Item.objects.count()
        res = self.client.post('/api/item/', {'roomID': '1234', 'parent_area': 'Mystic Forest',
                                              'short': 'The ghostly remnant of Silver Megatech Security Armour',
                                              'exa_1': 'A faint, ghostly outline.'}, format='json')
        self.assertEqual(res.data['status'], 'ignored')
        self.assertEqual(models.Item.objects.count(), n)
        m = self.client.get(f'/api/area/{self.area.id}/summary/').data['monsters'][0]
        self.assertEqual((m['kills'], m['class_max'], m['coins_avg'], m['hp_avg'], m['hp_max'], m['carries']),
                         (2, 700, 20, 1000, 1100, [{'name': 'A waddle', 'item': None}]))


class UnseenTests(ApiTestBase):
    def test_unseen(self):
        from data import map_import
        map_import.load(MapImportTests.MAP, log=lambda *a: None)
        pinnacle = models.Area.objects.get(name='Pinnacle')
        self.assertEqual(self.client.get('/api/room/vnum/1/unseen/').data['vnums'], [1, 2])
        self.auth()
        self.client.post('/api/room/', {'roomID': '1', 'parent_area': 'Pinnacle'}, format='json')
        self.assertEqual(self.client.get('/api/room/vnum/1/unseen/').data['vnums'], [2])
        # Monsters with no description or no lore yet are listed for examining, ones with both aren't
        models.Monster.objects.create(short='A bored guard', parent_area=pinnacle)
        models.Monster.objects.create(short='A busy guard', parent_area=pinnacle, description='Busy.',
                                      lore={'Race': 'human'})
        models.Monster.objects.create(short='A quiet guard', parent_area=pinnacle, description='Quiet.')
        self.assertEqual(self.client.get('/api/room/vnum/1/unseen/').data['undescribed'],
                         ['A bored guard', 'A quiet guard'])
        areas = {a['name']: a for a in self.client.get('/api/area/unseen/').data}
        self.assertEqual((areas['Pinnacle']['seen'], areas['Pinnacle']['unseen'], areas['Pinnacle']['first_unseen']), (1, 1, 2))
        self.assertEqual(self.client.get(f'/api/area/{pinnacle.id}/map/').data['visited'], [1])
        listed = self.client.get('/api/area/?counts=1&search=pinnacle').data['results'][0]
        self.assertEqual(listed['rooms_seen'], 1)


class VisitTests(ApiTestBase):
    def test_visits(self):
        from data import map_import
        map_import.load(MapImportTests.MAP, log=lambda *a: None)
        self.auth()
        for who in ('byron', 'Byron', 'toren'):
            self.client.post('/api/room/', {'roomID': '1', 'parent_area': 'Pinnacle', 'character': who}, format='json')
        self.client.post('/api/room/', {'roomID': '2', 'parent_area': 'Pinnacle', 'character': 'byron'}, format='json')
        page = self.client.get('/api/room/vnum/1/').data
        self.assertEqual(sorted((v['character'], v['times']) for v in page['visits']), [('byron', 2), ('toren', 1)])
        pinnacle = models.Area.objects.get(name='Pinnacle')
        by = self.client.get(f'/api/area/{pinnacle.id}/map/').data['visited_by']
        self.assertEqual((sorted(by['byron']), by['toren']), ([1, 2], [1]))
        areas = self.client.get('/api/characters/byron/visited/').data
        self.assertEqual([(a['area'], a['visited'], a['rooms']) for a in areas], [('Pinnacle', 2, 2)])


class MonsterEditTests(ApiTestBase):
    def test_staff_edit(self):
        mob = models.Monster.objects.create(short='The 3 of Hearts', parent_area=self.area, description='A card.')
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        res = self.client.patch(f'/api/monster/{mob.id}/', {'short': 'The Three of Hearts', 'notes': 'Garden.',
                                                           'area_name': 'Mystic Forest'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        mob.refresh_from_db()
        self.assertEqual((mob.short, mob.notes, mob.parent_area_id), ('The Three of Hearts', 'Garden.', self.area.id))


class RoomSearchAnswerTests(ApiTestBase):
    def test_room_wide_search_answer(self):
        self.auth()
        data = {'roomID': '1234', 'parent_area': 'Mystic Forest'}
        for n, noun in enumerate(('chamber', 'floor', 'walls', 'stars'), 1):
            data[f'noun_{n}'] = noun
            data[f'noun_{n}_look_1'] = f'The {noun}.'
            data[f'noun_{n}_search_1'] = 'You see the glowing pedestal.'
        data['noun_4_search_1'] = 'You find a star map!'
        self.client.post('/api/room/', data, format='json')
        d = models.Room.objects.get(roomID=1234).room_details
        self.assertEqual(d['search'], 'You see the glowing pedestal.')
        self.assertEqual(d['nouns']['floor'], {'look': 'The floor.'})
        self.assertEqual(d['nouns']['stars']['search'], 'You find a star map!')


class ThoughtWaveCutTests(ApiTestBase):
    def test_cut_line_left_out(self):
        from data import item_parse
        ev = item_parse.parse_thought_wave(['This None has mystical defenses.', 'This None is best defended against'], {})
        self.assertEqual((ev['offense'], ev.get('best')), (['has mystical defenses'], None))


class FightTests(ApiTestBase):
    def test_fights(self):
        mob = models.Monster.objects.create(short='A fat turkey waddling around', parent_area=self.area, description='Fat.')
        self.auth()
        post = {'parent_area': 'Mystic Forest', 'roomID': '1234', 'character': 'Byron', 'fight_killer': 'Byron',
                'fight_rounds': '4', 'fight_damage_dealt': '12,000', 'fight_damage_received': '300', 'fight_xp': '5000',
                'fight_coins': '20', 'fight_class': '0'}
        self.assertEqual(self.client.post('/api/monster/', {**post, 'short': 'A lean goose'}, format='json').status_code, 404)
        # The death line names it shorter than the room does: still this monster
        self.client.post('/api/monster/', {**post, 'short': 'The fat turkey'}, format='json')
        self.client.post('/api/monster/', {**post, 'short': 'A fat turkey waddling around', 'fight_rounds': '2',
                                           'fight_xp': '7000'}, format='json')
        f = self.client.get(f'/api/monster/{mob.id}/').data['fights']
        self.assertEqual((f['count'], f['rounds_avg'], f['rounds_best'], f['xp_best'], f['damage_dealt_avg']),
                         (2, 3, 2, 7000, 12000))
        self.assertIsNone(f['class'])
        self.assertEqual(f['recent'][0]['character'], 'byron')
        self.assertEqual(models.MonsterSighting.objects.count(), 0)

    def test_member_is_not_its_pack(self):
        pack = models.Monster.objects.create(short='A Small Kresh Pack', parent_area=self.area, description='Kresh.')
        self.auth()
        post = {'parent_area': 'Mystic Forest', 'roomID': '1234', 'character': 'Byron', 'fight_rounds': '1'}
        # One kresh of the pack died: not a kill of the pack
        self.assertEqual(self.client.post('/api/monster/', {**post, 'short': 'Kresh'}, format='json').status_code, 404)
        warrior = models.Monster.objects.create(short='A kresh warrior', parent_area=self.area, description='One.')
        self.client.post('/api/monster/', {**post, 'short': 'Kresh'}, format='json')
        self.assertEqual((pack.fights.count(), warrior.fights.count()), (0, 1))
        # The death line's name ending the room's is that one
        gob = models.Monster.objects.create(short='An evil-looking boggoblin', parent_area=self.area, description='Ugly.')
        self.client.post('/api/monster/', {**post, 'short': 'Boggoblin'}, format='json')
        self.assertEqual(gob.fights.count(), 1)

    def test_list_has_fight_numbers(self):
        mob = models.Monster.objects.create(short='A goose', parent_area=self.area, description='Honk.',
                                            lore={'race': 'goose', 'alignment': 'evil', 'threat': 'easy'})
        for coins, xp in ((10, 100), (30, 300)):
            models.MonsterFight.objects.create(monster=mob, coins=coins, xp=xp, rounds=2, monster_class=5000)
        models.MonsterSighting.objects.create(monster=mob, room=self.room, times_seen=4)
        models.ItemSighting.objects.create(room=self.room, monster=mob, name='A feather', name_key='feather')
        row = next(m for m in self.client.get('/api/monster/?search=goose').data['results'])
        self.assertEqual((row['kills'], row['coins_avg'], row['coins_max'], row['class_max'], row['xp_avg'], row['xp_max'],
                          row['rounds_avg'], row['times_seen'], row['items_carried'], row['race'], row['alignment']),
                         (2, 20, 30, 5000, 200, 300, 2.0, 4, 1, 'goose', 'evil'))

    def test_died_before_examined(self):
        self.auth()
        base = {'parent_area': 'Mystic Forest', 'roomID': '1234', 'short': 'A skeleton', 'size': 0, 'scaler': 0, 'notes': 'None'}
        # The kill report comes first: the monster is stored by name, with the death line's name as its short name
        res = self.client.post('/api/monster/', {'parent_area': 'Mystic Forest', 'roomID': '1234', 'short': 'A skeleton',
                                                 'fight_short_name': 'Fred', 'fight_rounds': '1'}, format='json')
        self.assertEqual(res.status_code, 201)
        mob = models.Monster.objects.get(short='A skeleton')
        self.assertEqual((mob.description, mob.short_name, mob.fights.count()), ('', 'Fred', 1))
        # Then the name-only post: the same monster
        self.client.post('/api/monster/', {**base, 'description': ''}, format='json')
        self.assertEqual(models.Monster.objects.filter(short='A skeleton').count(), 1)
        # Examined later: it fills that one in
        self.client.post('/api/monster/', {**base, 'description': 'Bones, walking.'}, format='json')
        self.assertEqual(list(models.Monster.objects.filter(short='A skeleton').values_list('id', 'description')),
                         [(mob.id, 'Bones, walking.')])
        # And a name-only post after that is still that one
        self.client.post('/api/monster/', {**base, 'description': ''}, format='json')
        self.assertEqual(models.Monster.objects.filter(short='A skeleton').count(), 1)

    def test_short_name_kept_and_found_by(self):
        mob = models.Monster.objects.create(short='A very dark shadow, floating in the night air',
                                            parent_area=self.area, description='Dark.')
        self.auth()
        post = {'parent_area': 'Mystic Forest', 'character': 'Byron', 'fight_rounds': '3'}
        self.client.post('/api/monster/', {**post, 'short': mob.short, 'fight_short_name': 'Vesperia'}, format='json')
        mob.refresh_from_db()
        self.assertEqual(mob.short_name, 'Vesperia')
        # A later kill posted under the name the death line gave goes on it too
        self.assertEqual(self.client.post('/api/monster/', {**post, 'short': 'Vesperia'}, format='json').status_code, 201)
        self.assertEqual(models.MonsterFight.objects.filter(monster=mob).count(), 2)
        self.assertEqual(self.client.get(f'/api/monster/{mob.id}/').data['short_name'], 'Vesperia')


class ItemVersionTests(ApiTestBase):
    """The Land v2.0's items: The Land's by name and examine, with bigger numbers."""
    EXA = ['A stone axe', 'A rough stone axe.', 'It looks heavy.']

    def lore(self, wc):
        return {f'lore_{n}': line for n, line in enumerate(
            ['You carefully study A stone axe...', '--- A stone axe ---', 'Type:       axe', '--- Quality ---',
             f'Weapon Class breakdown (total: {wc}):', f'Edged     : {wc}'], 1)}

    def post(self, area, wc, exa=True):
        body = {'parent_area': area, **self.lore(wc)}
        if exa:
            body.update({f'exa_{n}': line for n, line in enumerate(self.EXA, 1)})
        else:
            body['short'] = 'A stone axe'
        return self.client.post('/api/item/', body, format='json')

    def test_other_numbers_in_another_area_is_its_own_version(self):
        v2 = models.Area.objects.create(name='The Land v2.0')
        self.auth()
        self.post('Mystic Forest', 10)
        self.post('The Land v2.0', 20)
        axes = models.Item.objects.filter(short='A stone axe').order_by('id')
        self.assertEqual([(a.wc_total, a.variant_area_id) for a in axes], [(10, None), (20, v2.id)])
        # Each area's next copy updates its own version, rolled numbers the last posted
        self.post('The Land v2.0', 21)
        self.post('Mystic Forest', 11)
        self.assertEqual([(a.wc_total, a.variant_area_id) for a in axes.all()], [(11, None), (21, v2.id)])
        # The same numbers in another area: still the one item
        self.post('Nowhere Known', 11)
        self.assertEqual(axes.count(), 2)

    def test_lore_of_a_carried_one_then_its_examine(self):
        v2 = models.Area.objects.create(name='The Land v2.0')
        self.auth()
        self.post('Mystic Forest', 10)
        # A bard's lore of what a v2.0 monster carries: v2.0's version, not The Land's numbers changed
        self.post('The Land v2.0', 30, exa=False)
        shared = models.Item.objects.get(short='A stone axe', variant_area=None)
        self.assertEqual(shared.wc_total, 10)
        version = models.Item.objects.get(variant_area=v2)
        self.assertEqual((version.wc_total, version.description), (30, ''))
        # Looted and examined after the kill: that version is filled in, no third copy
        self.post('The Land v2.0', 30)
        self.assertEqual(models.Item.objects.filter(short='A stone axe').count(), 2)
        version.refresh_from_db()
        self.assertEqual(version.description, 'A rough stone axe.')


class SameNameOtherAreaTests(ApiTestBase):
    def test_fight_stays_in_its_area(self):
        models.Area.objects.create(name='The Land v2.0')
        v1 = models.Monster.objects.create(short='A Stonedowner Artisan', parent_area=self.area, description='Busy.')
        self.auth()
        post = {'short': 'A Stonedowner Artisan', 'fight_rounds': '1'}
        # v2.0's isn't posted yet: not put on The Land's
        res = self.client.post('/api/monster/', {**post, 'parent_area': 'The Land v2.0'}, format='json')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(v1.fights.count(), 0)
        # An area 3kpi doesn't know still finds it by name
        self.client.post('/api/monster/', {**post, 'parent_area': 'Nowhere Known'}, format='json')
        self.assertEqual(v1.fights.count(), 1)


class DarkRoomTests(ApiTestBase):
    def test_dark_room_kept_and_description_not_wiped(self):
        self.auth()
        self.client.post('/api/room/', {'roomID': '41274', 'room_short': 'Darkness', 'dark': '1'}, format='json')
        room = models.Room.objects.get(roomID=41274)
        self.assertTrue(room.room_details.get('dark'))
        room.room_long = 'A glen.'
        room.save()
        self.client.post('/api/room/', {'roomID': '41274', 'room_short': 'Darkness', 'dark': '1'}, format='json')
        room.refresh_from_db()
        self.assertEqual((room.room_long, room.room_details.get('dark')), ('A glen.', True))
