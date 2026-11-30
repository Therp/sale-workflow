Glue module between `sale_stock_reference_by_line` and `sale_mrp`, installed
automatically when both are present.

`sale_stock_reference_by_line` procures the sale order lines itself and then
lets core check them again with `_get_qty_procurement`. For a kit, `sale_mrp`
computes that quantity from the component moves, but only counts moves that end
in a customer location. A kit sold to another company of the database ships to
the inter-company transit location, counts as 0, and core procures it a second
time: every component ends up twice on the delivery.

For kit lines whose moves (returns aside) all end outside a customer location,
this module makes `_get_qty_procurement` return the quantity passed in
`previous_product_uom_qty`: the quantity just procured on confirmation, or the
previous quantity on a quantity change, so only the difference gets procured.
All other lines keep the quantity computed by `sale_mrp`.
