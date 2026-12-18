import unittest
from decimal import Decimal
from customs import order_details_from_rows

class OrderAmountTests(unittest.TestCase):
 def row(self,hs,price,units,boxes,shipment):
  return {'报关HSCODE':hs,'中文报关名':'商品'+hs,'唯一/默认报关单价':price,
          '商品总数':units,'箱子总数':boxes,'货件编号':shipment,'_amount':Decimal('999999')}
 def test_merged_hs_uses_mean_price_times_total_units_not_cartons_or_forwarder_amount(self):
  rows=[self.row('01','10',20,2,'FBA1'),self.row('01','20',80,8,'FBA2')]
  hs,items,qty,price,amount=order_details_from_rows(rows)[0]
  self.assertEqual(qty,100);self.assertEqual(price,15)
  self.assertEqual(amount,Decimal('1500'))
 def test_multiple_hs_order_total_sums_new_line_amounts(self):
  rows=[self.row('01','10',20,2,'FBA1'),self.row('01','20',80,8,'FBA2'),
        self.row('02','7.25',3,1,'FBA1')]
  details=order_details_from_rows(rows)
  self.assertEqual([d[0] for d in details],['01','02'])
  self.assertEqual(sum(d[4] for d in details),Decimal('1521.75'))
 def test_no_new_rounding_of_arithmetic_mean(self):
  rows=[self.row('01',str(p),1,1,'FBA1') for p in (1,1,2)]
  detail=order_details_from_rows(rows)[0]
  self.assertEqual(detail[4],detail[3]*detail[2])

if __name__=='__main__':unittest.main()
