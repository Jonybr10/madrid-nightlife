import copy,unittest
from ticket_readiness import build_readiness,row
DAY='2026-12-31'; S='https://example.com/events/1'; OTHER='https://example.com/events/2'
def event(**kw):
 e={'id':'e','date':'2027-01-01','price':15,'currency':'EUR','source':S,'ticket':S,'priceSource':S,'checkedAt':DAY,'priceBasis':'advertised','advertisedTicketPrices':[{'channel':'presale','price':15,'currency':'EUR','source':S}]};e.update(kw);return e
def one(**kw):return row(event(**kw),DAY,'world')
class Tests(unittest.TestCase):
 def test_valid(self):self.assertEqual(one()['numericPriceState'],'dated_source_bound_advertised_record')
 def test_soldout_channel_not_stock(self):
  r=one(ticketAvailability={'metric':'ticket_status','value':'sold_out_reported','source':S,'channel':'Test platform','checkedAt':DAY});self.assertEqual(r['availabilityState'],'sold_out_reported');self.assertIsNone(r['actualCurrentInventory']);self.assertIsNone(r['salesCount'])
 def test_guestlist_report_only(self):
  r=one(ticketAvailability={'metric':'ticket_status','value':'guest_list_reported','source':S,'channel':'Organizer list','checkedAt':DAY});self.assertEqual(r['availabilityState'],'guest_list_reported');self.assertIsNone(r['actualCurrentInventory'])
 def test_guestlist_text_not_verified(self):self.assertEqual(one(priceBasis='guest list pending')['availabilityState'],'unknown')
 def test_different_event_source(self):self.assertEqual(one(ticketAvailability={'metric':'ticket_status','value':'sold_out_reported','source':OTHER,'channel':'Test platform','checkedAt':DAY})['availabilityState'],'invalid_status_held')
 def test_past(self):self.assertEqual(one(date='2026-12-01')['advertisedTariffs'][0]['state'],'historical_advertised_tariff')
 def test_old_tariff_for_future(self):self.assertEqual(one(priceBasis='historical price')['numericPriceState'],'historical_numeric_record')
 def test_cancelled(self):self.assertEqual(one(status='cancelled')['advertisedTariffs'][0]['state'],'held_event_date_or_inactive')
 def test_undated(self):self.assertEqual(one(checkedAt=None)['advertisedTariffs'][0]['state'],'advertised_tariff_date_unbound')
 def test_date_history_exact(self):self.assertEqual(one(checkedAt=None,priceHistory=[{'source':S,'date':DAY,'price':15,'currency':'EUR'}])['advertisedTariffs'][0]['dateBasis'],'exact_amount_currency_source_history_date')
 def test_date_history_missing_currency(self):self.assertEqual(one(checkedAt=None,priceHistory=[{'source':S,'date':DAY,'price':15}])['advertisedTariffs'][0]['dateBasis'],'exact_amount_source_history_date_currency_on_advertisement_only')
 def test_currency_conflict(self):self.assertEqual(one(priceHistory=[{'source':S,'date':DAY,'price':15,'currency':'USD'}])['advertisedTariffs'][0]['dateBasis'],'currency_conflict_held')
 def test_future_date(self):self.assertEqual(one(checkedAt='2027-01-01')['advertisedTariffs'][0]['state'],'advertised_tariff_date_unbound')
 def test_no_currency_inference(self):self.assertEqual(one(currency=None)['numericPriceState'],'numeric_currency_unbound')
 def test_zero_not_free_access(self):
  r=one(price=0,advertisedTicketPrices=[]);self.assertEqual(r['recordedPrice'],0);self.assertIsNone(r['checkoutTotal']);self.assertEqual(r['availabilityState'],'unknown')
 def test_boolean_and_negative(self):
  for p in (True,-1,float('nan')):self.assertEqual(one(price=p)['numericPriceState'],'invalid_amount_held')
 def test_source_mismatch(self):self.assertEqual(one(priceSource=OTHER)['invalidRecords']['advertised'],1)
 def test_price_source_self_reference_not_binding(self):
  a={'channel':'presale','price':15,'currency':'EUR','source':OTHER};self.assertEqual(one(priceSource=OTHER,advertisedTicketPrices=[a])['invalidRecords']['advertised'],1)
 def test_valid_ticket_anchor(self):
  a={'channel':'presale','price':15,'currency':'EUR','source':OTHER};self.assertEqual(one(ticket=OTHER,priceSource=OTHER,advertisedTicketPrices=[a])['advertisedTariffs'][0]['state'],'dated_source_bound_advertised_tariff')
 def test_explicit_future_ad_date_not_overwritten(self):
  a={'channel':'presale','price':15,'currency':'EUR','source':S,'checkedAt':'2027-01-01'};self.assertEqual(one(advertisedTicketPrices=[a])['advertisedTariffs'][0]['state'],'advertised_tariff_conflict_held')
 def test_unsafe_source(self):self.assertEqual(one(advertisedTicketPrices=[{'channel':'presale','price':15,'currency':'EUR','source':'https://user:pass@example.com/events/1'}])['invalidRecords']['advertised'],1)
 def test_channel_injection(self):self.assertEqual(one(advertisedTicketPrices=[{'channel':'<img>','price':15,'currency':'EUR','source':S}])['invalidRecords']['advertised'],1)
 def test_fee_mismatch(self):self.assertEqual(one(priceHistory=[{'source':S,'date':DAY,'price':15,'basePrice':10,'bookingFee':4}])['invalidRecords']['history'],1)
 def test_duplicate_event(self):self.assertRaises(ValueError,build_readiness,{'events':[event()]},{'events':[event()]},DAY)
 def test_immutable(self):
  m={'events':[event()]};w={'events':[]};before=copy.deepcopy(m);a=build_readiness(m,w,DAY);self.assertEqual(m,before);self.assertEqual(a,build_readiness(m,w,DAY));self.assertIsNone(a['currentStockCoverage'])
if __name__=='__main__':unittest.main(verbosity=2)
