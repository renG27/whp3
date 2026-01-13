from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class StockLocation(models.Model):
    _inherit = 'stock.location'

    # --- 1. Hierarchy Flags ---
    x_is_rack = fields.Boolean(string="Is a Rack (Parent)")
    x_is_bin = fields.Boolean(string="Is a Bin (Storage)")

    # --- 2. Renter Logic ---
    # Diisi di Rak Induk
    x_renter_id = fields.Many2one('res.partner', string="Renter (Owner)", domain="[('is_company','=',True)]")
    
    # Otomatis turun ke Bin Anak
    x_bin_renter_id = fields.Many2one('res.partner', string="Bin Renter", 
                                      related='location_id.x_renter_id', store=True, readonly=True)

    # --- 3. Capacity Logic (Only for Bin) ---
    x_max_capacity = fields.Float(string="Max Capacity (Units)", default=0.0)
    x_current_stock = fields.Float(string="Current Stock", compute='_compute_current_stock')
    x_occupancy_rate = fields.Float(string="Occupancy %", compute='_compute_current_stock')
    
    x_child_bin_count = fields.Integer(string="Total Bins", compute='_compute_child_bins')

    x_aggr_max_capacity = fields.Float(string="Total Max Capacity", compute='_compute_rack_aggregate')
    x_aggr_current_stock = fields.Float(string="Total Used", compute='_compute_rack_aggregate')
    x_aggr_available = fields.Float(string="Total Available", compute='_compute_rack_aggregate')

    def _compute_rack_aggregate(self):
        for loc in self:
            if loc.x_is_rack:
                # Ambil semua Bin di bawah Rak ini
                child_bins = self.env['stock.location'].search([
                    ('location_id', '=', loc.id),
                    ('x_is_bin', '=', True)
                ])
                # Sum (Jumlahkan)
                loc.x_aggr_max_capacity = sum(child_bins.mapped('x_max_capacity'))
                loc.x_aggr_current_stock = sum(child_bins.mapped('x_current_stock'))
                loc.x_aggr_available = loc.x_aggr_max_capacity - loc.x_aggr_current_stock
            
            elif loc.x_is_bin:
                # Jika Bin, ambil data dirinya sendiri
                loc.x_aggr_max_capacity = loc.x_max_capacity
                loc.x_aggr_current_stock = loc.x_current_stock
                loc.x_aggr_available = loc.x_max_capacity - loc.x_current_stock
            
            else:
                loc.x_aggr_max_capacity = 0
                loc.x_aggr_current_stock = 0
                loc.x_aggr_available = 0
                
    def _compute_child_bins(self):
        for loc in self:
            if loc.x_is_rack:
                # Hitung lokasi yang parent-nya adalah loc ini DAN dia adalah Bin
                loc.x_child_bin_count = self.env['stock.location'].search_count([
                    ('location_id', '=', loc.id),
                    ('x_is_bin', '=', True)
                ])
            else:
                loc.x_child_bin_count = 0

    @api.depends('x_is_bin')
    def _compute_current_stock(self):
        for loc in self:
            if loc.x_is_bin:
                quants = self.env['stock.quant'].search([('location_id', '=', loc.id)])
                loc.x_current_stock = sum(quants.mapped('quantity'))
                
                if loc.x_max_capacity > 0:
                    loc.x_occupancy_rate = (loc.x_current_stock / loc.x_max_capacity) * 100
                else:
                    loc.x_occupancy_rate = 0.0
            else:
                loc.x_current_stock = 0
                loc.x_occupancy_rate = 0

    # --- 4. Constraints (REVISI: Rak boleh Internal, tapi Bin wajib punya Induk Rak) ---
    @api.constrains('x_is_bin', 'usage', 'location_id')
    def _check_bin_rules(self):
        for loc in self:
            if loc.x_is_bin:
                if loc.usage != 'internal':
                    raise ValidationError(_("Configuration Error: A Bin must be an 'Internal' location type."))
                
                # Validasi: Bin harus punya induk berupa RAK
                if not loc.location_id.x_is_rack:
                    raise ValidationError(_("Hierarchy Error: A Bin (%s) must be located directly inside a Parent Rack.") % loc.name)

# --- WAREHOUSE CONFIGURATION ---
class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    default_docking_location_id = fields.Many2one(
        'stock.location', 
        string="3PL Docking Area",
        domain="[('usage', '=', 'internal')]",
        help="Lokasi transit untuk barang masuk (WH/IN) sebelum dipindahkan ke Rak."
    )
    x_enforce_docking_on_receipt = fields.Boolean(string="Auto-Set Docking on Receipts", 
                                                  help="Jika dicentang, semua WH/IN akan otomatis diarahkan ke Docking Area di atas.")