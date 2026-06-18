# -*- coding: utf-8 -*-
# Import modules
import hashlib
from django.core.management.base import BaseCommand
from artemiscan.management.commands import ArtemiscanParser
import requests
import re
import json
from artemiscan.settings import BASE_DIR
import os.path

# Import Models
from api.models import mas_investor_alert_list, mas_investor_alert_list_al

# MAS Investors Alert List URL
# https://www.mas.gov.sg/investor-alert-list?page=1&rows=All
mas_alert_list = 'https://www.mas.gov.sg/api/v1/ialsearch?json.nl=map&wt=json&rows=10000&q=*:*&sort=date_dt+desc&start=0'

# output methods
TAB = u" "*4
JSON_PATH = os.path.join(BASE_DIR, 'api', 'private', 'data_parse_1.json')

class Command(BaseCommand):
    help = "Parse MAS Investors Alert List"

    def handle(self, *args, **options):
        self.stdout.write("Start parsing [MAS Investors Alert List]")
        try:
            self.stdout.write(u' '.join([TAB, "requesting information from", mas_alert_list]))
            try:
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                    'Accept': 'application/json, text/plain, */*',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Referer': 'https://www.mas.gov.sg/',
                    'Origin': 'https://www.mas.gov.sg',
                    'Connection': 'keep-alive',
                }
                result = requests.get(mas_alert_list, verify=False, headers=headers, timeout=120)
                result.raise_for_status()
                data = result.json()
            except:
                self.stdout.write('Cannot call MAS api, get data from json file.')
                with open(JSON_PATH) as f:
                    data = json.load(f)

            # Get all the ids of list 1 from the db
            ids = list(mas_investor_alert_list.objects.all().values_list('id', flat=True))
            new_ids = []

            for doc in data['response']['docs']:
                '''
                The doc looks like:
                {
                    u'relatedunregulatedpersonsid_s': u'',
                    u'notes_s': u'',
                    u'website_s': u'https://windbreakadvisorsllc.com/',
                    u'score': 1.0,
                    u'email_s': u'',
                    u'formername_t': [
                      u''
                    ],
                    u'relatedunregulatedpersons_s': u'',
                    u'unregulatedpersons_t': [
                      u'Windbreak Advisors LLC'
                    ],
                    u'alternativename_t': [
                      u''
                    ],
                    u'modifieddate_dt': u'2019-09-06T18:17:28.020Z',
                    u'address_s': u'T3, 13A-18, 296, Jalan Ampang, Kampung Berembang, 50540 Kuala Lumpur, Wilayah Persekutuan Kuala Lumpur ',
                    u'phonenumber_s': u'+603 2778 5382',
                    u'date_dt': u'2019-09-06T00:00:00Z',
                    u'id': u'5410'
                } or
                {
                    u'relatedunregulatedpersonsid_s': u'5404|5405',
                    u'notes_s': u'',
                    u'website_s': u'www.vangossumconsult.com',
                    u'score': 1.0,
                    u'email_s': u'',
                    u'formername_t': [
                      u''
                    ],
                    u'relatedunregulatedpersons_s': u'[{"id":"5404","unregulatedpersons":"Vipco Holdings Pte Ltd ","listingdate":"20/8/2019 12:00:00 AM"},{"id":"5405","unregulatedpersons":"VesMotion Pte Ltd","listingdate":"20/8/2019 12:00:00 AM"}]',
                    u'unregulatedpersons_t': [
                      u'Van Gossum Consult'
                    ],
                    u'alternativename_t': [
                      u'VGC'
                    ],
                    u'modifieddate_dt': u'2019-08-20T11:17:49.193Z',
                    u'address_s': u'Singapore: One Raffles Place, Tower 2, 1 Raffles Place #27-62 S048616\nLondon: 110 Bishopsgate, London, EC2N 4AY\nHong Kong: International Finance Centre, 8 Finance Street, Central, Hong Kong \n\n\n\n',
                    u'phonenumber_s': u'+44 0208 895 6910',
                    u'date_dt': u'2019-08-20T00:00:00Z',
                    u'id': u'5403'
                }
                '''
                unregulatedpersons_t = doc['unregulatedpersons_t'][0]
                if ('http' not in unregulatedpersons_t):
                    names = [s.strip() for s in re.split("; and|; | ; | / |, | , |\(Formerly known as, | \(Formerly known as |\(formerly known as | \(formerly known as |\(Also known as | \(Also known as |\(also known as | \(also known as | also known as |/", unregulatedpersons_t)]
                else:
                    names = [unregulatedpersons_t]

                # Get related_unregulated_persons
                related_unregulated_persons = []
                if doc['relatedunregulatedpersons_s']:
                    related_unregulated_persons_data = json.loads(doc['relatedunregulatedpersons_s'])
                    '''
                    related_unregulated_persons_data looks like:
                    [
                      {
                        u'id': u'5403',
                        u'unregulatedpersons': u'Van Gossum Consult',
                        u'listingdate': u'20/8/2019 12:00:00 AM'
                      },
                      {
                        u'id': u'5404',
                        u'unregulatedpersons': u'Vipco Holdings Pte Ltd ',
                        u'listingdate': u'20/8/2019 12:00:00 AM'
                      }
                    ]
                    '''
                    related_unregulated_persons = ['%s (%s)'.strip() % (related_unregulated_person.get('unregulatedpersons'), related_unregulated_person.get('listingdate')) for related_unregulated_person in related_unregulated_persons_data]

                other_registered_entities = filter(None, list(set(names + doc['alternativename_t'])))
                for name in names:
                    try:
                        if not name:
                            continue

                        rec, created = mas_investor_alert_list.objects.update_or_create(
                            name=name,
                            defaults=dict(
                                name=name,
                                hash_value=hashlib.sha1(name.encode('utf-8').strip()).hexdigest(),
                                address=doc.get('address_s'),
                                email=doc.get('email_s'),
                                phone_number=doc.get('phonenumber_s'),
                                website=doc.get('website_s'),
                                notes=doc.get('notes_s'),
                                alternative_names=doc['alternativename_t'],
                                other_registered_entities=list(other_registered_entities),
                                related_unregulated_persons=related_unregulated_persons,
                                former_names = doc['formername_t']
                            )
                        )

                        new_ids.append(rec.id)
                        if created:
                            self.stdout.write(u' '.join([TAB, u"+added:", str(rec.name)]))

                        # Add cleaned name as alias, if not similar to name
                        clean_name = ArtemiscanParser.clean(name)
                        if clean_name != name:
                            rec_al, created_al = mas_investor_alert_list_al.objects.update_or_create(
                                orig_id=rec,
                                allias=clean_name,
                                defaults=dict(
                                    orig_id=rec,
                                    allias=clean_name,
                                    quality=True,
                                )
                            )
                            if created_al:
                                self.stdout.write(u' '.join([TAB, u"   +alias:", clean_name]))

                    except Exception as e:
                        self.stdout.write(u' '.join([TAB, "Exception inserting into database:", str(e)]))

        except Exception as e:
            self.stdout.write(u' '.join([TAB, "Exception parsing logic:", str(e)]))
        else:
            # Delete all old records
            old_ids = list(set(ids) - set(new_ids))
            if len(ids) > len(old_ids):
                mas_investor_alert_list.objects.filter(id__in=old_ids).delete()
                self.stdout.write('Removed: {} records successfully!'.format(len(old_ids)))

            self.stdout.write(u' '.join([TAB, "updating MAS Investors Alert List"]))

        self.stdout.write("Finish parsing [MAS Investors Alert List]")

        return
