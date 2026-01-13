from odoo import models, fields, tools

class ReportRenterOccupancy(models.Model):
    _name = 'report.renter.occupancy'
    _description = 'Renter Rack Occupancy Analysis'
    _auto = False # Ini kuncinya: Odoo tidak bikin tabel, tapi kita inject SQL View
    _rec_name = 'location_id'

    location_id = fields.Many2one('stock.location', string="Bin Location", readonly=True)
    renter_id = fields.Many2one('res.partner', string="Renter", readonly=True)
    
    max_capacity = fields.Float(string="Max Capacity", readonly=True)
    current_stock = fields.Float(string="Current Stock", readonly=True)
    occupancy_rate = fields.Float(string="Occupancy (%)", readonly=True)
    
    # Field kosong untuk kebutuhan grafik (Grouping)
    count_bins = fields.Integer(string="Bin Count", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW report_renter_occupancy AS (
                SELECT
                    l.id as id,
                    l.id as location_id,
                    l.x_bin_renter_id as renter_id,
                    l.x_max_capacity as max_capacity,
                    
                    -- Hitung Stok Fisik dari Stock Quant
                    COALESCE(SUM(q.quantity), 0) as current_stock,
                    
                    -- Hitung Persentase
                    CASE 
                        WHEN l.x_max_capacity > 0 THEN (COALESCE(SUM(q.quantity), 0) / l.x_max_capacity) * 100 
                        ELSE 0 
                    END as occupancy_rate,

                    1 as count_bins

                FROM stock_location l
                LEFT JOIN stock_quant q ON (l.id = q.location_id)
                
                WHERE l.x_is_bin = True 
                  AND l.usage = 'internal'
                  AND l.active = True
                
                GROUP BY l.id, l.x_bin_renter_id, l.x_max_capacity
            )
        """)