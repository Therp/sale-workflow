# Copyright 2026 Therp BV <https://therp.nl>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.tests import Form, TransactionCase


class TestSaleStockReferenceByLineMrp(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.customer = cls.env["res.partner"].create({"name": "Customer"})
        transit = cls.env.ref("stock.stock_location_inter_company")
        transit.active = True
        cls.sister = cls.env["res.partner"].create(
            {"name": "Sister company", "property_stock_customer": transit.id}
        )
        cls.comp1 = cls._create_product("component_1")
        cls.comp2 = cls._create_product("component_2")
        cls.kit = cls._create_kit("kit", [(cls.comp1, 1), (cls.comp2, 3)])

    @classmethod
    def _create_product(cls, name):
        return cls.env["product.product"].create({"name": name, "is_storable": True})

    @classmethod
    def _create_kit(cls, name, components):
        kit = cls._create_product(name)
        cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": kit.product_tmpl_id.id,
                "type": "phantom",
                "bom_line_ids": [
                    Command.create({"product_id": product.id, "product_qty": qty})
                    for product, qty in components
                ],
            }
        )
        return kit

    def _sell(self, partner, product, qty=1):
        sale = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": qty})
                ],
            }
        )
        sale.action_confirm()
        return sale

    def _move_qty(self, sale, skip_states=("cancel",)):
        moves = sale.order_line.move_ids.filtered(lambda m: m.state not in skip_states)
        return {
            product: sum(
                moves.filtered(lambda m, p=product: m.product_id == p).mapped(
                    "product_uom_qty"
                )
            )
            for product in moves.product_id
        }

    def test_inter_company_kit(self):
        """A kit sold to another company is procured once, and a quantity
        change procures only the difference."""
        sale = self._sell(self.sister, self.kit)
        self.assertEqual(self._move_qty(sale), {self.comp1: 1, self.comp2: 3})
        sale.order_line.product_uom_qty = 2
        self.assertEqual(self._move_qty(sale), {self.comp1: 2, self.comp2: 6})
        sale.order_line.product_uom_qty = 1
        self.assertEqual(self._move_qty(sale), {self.comp1: 1, self.comp2: 3})

    def test_inter_company_kit_cancelled_delivery(self):
        """Once the delivery is cancelled, a quantity change procures the
        whole quantity again."""
        sale = self._sell(self.sister, self.kit)
        sale.picking_ids.action_cancel()
        sale.order_line.product_uom_qty = 2
        self.assertEqual(self._move_qty(sale), {self.comp1: 2, self.comp2: 6})

    def test_customer_kit_cancelled_delivery(self):
        """A kit shipped to a customer keeps sale_mrp's count: after a cancelled
        delivery, a quantity change procures the whole quantity again."""
        sale = self._sell(self.customer, self.kit)
        sale.picking_ids.action_cancel()
        sale.order_line.product_uom_qty = 2
        self.assertEqual(self._move_qty(sale), {self.comp1: 2, self.comp2: 6})

    def test_customer_kit_refunded_return(self):
        """A kit shipped to a customer keeps sale_mrp's count: after a return
        with refund, a quantity change procures the returned kit again."""
        sale = self._sell(self.customer, self.kit)
        delivery = sale.picking_ids
        for move in delivery.move_ids:
            move.quantity = move.product_uom_qty
        delivery.move_ids.picked = True
        delivery.button_validate()
        return_form = Form(
            self.env["stock.return.picking"].with_context(
                active_ids=delivery.ids,
                active_id=delivery.id,
                active_model="stock.picking",
            )
        )
        return_wizard = return_form.save()
        for line in return_wizard.product_return_moves:
            line.write({"quantity": line.move_id.quantity, "to_refund": True})
        res = return_wizard.action_create_returns()
        return_picking = self.env["stock.picking"].browse(res["res_id"])
        for move in return_picking.move_ids:
            move.quantity = move.product_uom_qty
        return_picking.move_ids.picked = True
        return_picking.button_validate()
        sale.order_line.product_uom_qty = 2
        self.assertEqual(
            self._move_qty(sale, skip_states=("done", "cancel")),
            {self.comp1: 2, self.comp2: 6},
        )

    def test_nested_kit(self):
        """Regression: a kit inside a kit procures every component once."""
        plain = self._create_product("plain_component")
        outer_kit = self._create_kit("outer_kit", [(plain, 1), (self.kit, 2)])
        sale = self._sell(self.customer, outer_kit)
        self.assertEqual(self._move_qty(sale), {plain: 1, self.comp1: 2, self.comp2: 6})

    def test_inter_company_non_kit(self):
        """Regression: a product without kit BoM keeps the core behaviour."""
        sale = self._sell(self.sister, self.comp1, qty=4)
        sale.order_line.product_uom_qty = 5
        self.assertEqual(self._move_qty(sale), {self.comp1: 5})
