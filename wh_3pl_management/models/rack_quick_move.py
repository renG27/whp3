from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class RackQuickMove(models.Model):
    _name = 'rack.quick.move'
    _description = 'Rack Ad-Hoc Move'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    date = fields.Datetime(string='Date', default=fields.Datetime.now, tracking=True, required=True)

    move_type = fields.Selection([
        ('docking', 'Docking Putaway'),
        ('internal', 'Internal Transfer')
    ], string='Operation Type', required=True, default='docking')

    # State: Draft -> Approval -> Done
    state = fields.Selection([
        ('draft', 'Draft'),
        ('approval', 'Waiting Approval'),
        ('done', 'Done'),
        ('cancel', 'Cancelled')
    ], string='Status', default='draft', tracking=True)

    renter_id = fields.Many2one('res.partner', string='Renter', required=True, domain="[('is_company','=',True)]")
    line_ids = fields.One2many('rack.quick.move.line', 'move_id', string='Move Lines')

    # --- ACTION SUBMIT (OPERATOR) ---
    def action_submit(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Please add at least one line."))
        
        # Validasi Awal
        for line in self.line_ids:
            # Validasi Qty vs Availability (Warning)
            if line.qty > line.qty_available:
                 # Kita bisa Block atau cuma Warning. Disini kita block agar disiplin.
                 raise UserError(_("Line %s: Not enough stock! Avail: %s") % (line.product_id.name, line.qty_available))
            
            # Validasi Kapasitas
            if line.dest_free_space < line.qty and line.location_dest_id.x_max_capacity > 0:
                 raise UserError(_("Bin %s Not Enough Space! Free: %s") % (line.location_dest_id.name, line.dest_free_space))
        
        self.write({'state': 'approval'})

    # --- ACTION APPROVE (MANAGER) ---
    def action_approve(self):
        self.ensure_one()
        for line in self.line_ids:
            # Eksekusi Stock Move
            move = self.env['stock.move'].create({
                'name': f'{self.move_type.upper()}: {self.name}',
                'product_id': line.product_id.id,
                'product_uom': line.product_id.uom_id.id,
                'product_uom_qty': line.qty,
                'location_id': line.location_id.id,
                'location_dest_id': line.location_dest_id.id,
                'origin': self.name,
                'restrict_partner_id': self.renter_id.id,
                'date': self.date,
            })
            move._action_confirm()
            move._action_assign()
            move.move_line_ids.write({'qty_done': line.qty})
            move._action_done()

        self.write({'state': 'done'})

    # --- CANCEL & RESET ---
    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                 raise UserError("Cannot cancel Done document.")
            rec.state = 'cancel'

    def action_draft(self):
        self.write({'state': 'draft'})

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('rack.quick.move') or _('New')
        return super(RackQuickMove, self).create(vals)


class RackQuickMoveLine(models.Model):
    _name = 'rack.quick.move.line'
    _description = 'Quick Move Line'

    move_id = fields.Many2one('rack.quick.move', string='Move', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    
    # Source
    location_id = fields.Many2one('stock.location', string='From Bin', required=True)
    qty_available = fields.Float(string='Stock Available', compute='_compute_source_availability')

    # Destination
    location_dest_id = fields.Many2one('stock.location', string='To Bin', required=True,
                                       domain="[('x_is_bin', '=', True)]")
    dest_free_space = fields.Float(string='Free Space', compute='_compute_dest_capacity')

    qty = fields.Float(string='Transfer Qty', default=1.0)

    # --- Logic Computes ---
    @api.depends('location_id', 'product_id', 'move_id.renter_id')
    def _compute_source_availability(self):
        for line in self:
            if line.location_id and line.product_id and line.move_id.renter_id:
                quants = self.env['stock.quant'].search([
                    ('location_id', '=', line.location_id.id),
                    ('product_id', '=', line.product_id.id),
                    ('owner_id', '=', line.move_id.renter_id.id)
                ])
                line.qty_available = sum(quants.mapped('quantity'))
            else:
                line.qty_available = 0.0

    @api.depends('location_dest_id', 'location_dest_id.x_current_stock')
    def _compute_dest_capacity(self):
        for line in self:
            if line.location_dest_id and line.location_dest_id.x_max_capacity > 0:
                free = line.location_dest_id.x_max_capacity - line.location_dest_id.x_current_stock
                line.dest_free_space = max(0, free)
            else:
                line.dest_free_space = 999999.0 

    @api.onchange('product_id')
    def _onchange_product_set_source(self):
        if self.move_id.move_type == 'docking':
             warehouse = self.env['stock.warehouse'].search([], limit=1)
             if warehouse.default_docking_location_id:
                 self.location_id = warehouse.default_docking_location_id.id