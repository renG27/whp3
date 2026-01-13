from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class PickingGuideline(models.Model):
    _name = 'picking.guideline'
    _description = '3PL Picking Strategy (FIFO by Lot)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    
    # --- Header Info ---
    renter_id = fields.Many2one('res.partner', string='Renter (Owner)', required=True, 
                                domain="[('is_company','=',True)]", tracking=True)
    partner_id = fields.Many2one('res.partner', string='Customer (Destination)', required=True,
                                 help="Barang akan dikirim ke alamat customer ini.")
    
    date = fields.Datetime(string='Planned Date', default=fields.Datetime.now, required=True, tracking=True)
    
    # --- Status Pipeline ---
    state = fields.Selection([
        ('draft', 'Draft'),          
        ('process', 'In Progress'),  
        ('validation', 'Waiting Validation'), 
        ('done', 'Done'),            
        ('cancel', 'Cancelled')
    ], string='Status', default='draft', tracking=True, index=True)

    # --- Lines ---
    demand_line_ids = fields.One2many('picking.guideline.line', 'guideline_id', string='Demand Lines')
    detail_line_ids = fields.One2many('picking.guideline.detail', 'guideline_id', string='Picking Details')

    # --- BACKORDER LOGIC ---
    backorder_id = fields.Many2one('picking.guideline', string='Backorder of', readonly=True, 
                                   help="Dokumen Induk dari Backorder ini")
    
    backorder_count = fields.Integer(compute='_compute_backorder_count', string='Backorders')

    def _compute_backorder_count(self):
        for rec in self:
            rec.backorder_count = self.search_count([('backorder_id', '=', rec.id)])

    def action_view_backorders(self):
        return {
            'name': _('Backorders'),
            'type': 'ir.actions.act_window',
            'res_model': 'picking.guideline',
            'view_mode': 'tree,form',
            'domain': [('backorder_id', '=', self.id)],
            'context': {'create': False}
        }

    # --- Smart Button: Delivery Orders ---
    delivery_count = fields.Integer(string='Delivery Orders', compute='_compute_delivery_count')

    def _compute_delivery_count(self):
        for rec in self:
            rec.delivery_count = self.env['stock.picking'].search_count([('origin', '=', rec.name)])

    def action_view_deliveries(self):
        self.ensure_one()
        return {
            'name': _('Delivery Orders'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'tree,form',
            'domain': [('origin', '=', self.name)],
            'context': {'create': False}
        }

    # =========================================================
    # LOGIC 1: FIFO ENGINE (LOT BASED)
    # =========================================================
    def action_generate_guideline(self):
        self.ensure_one()
        if not self.demand_line_ids:
            raise UserError(_("Please add items to pick (Demand Lines) first."))

        self.detail_line_ids.unlink()
        lines_to_create = []
        
        for demand in self.demand_line_ids:
            qty_needed = demand.qty_needed
            qty_allocated_total = 0 
            
            if qty_needed <= 0:
                continue

            # --- CORE LOGIC FIFO OPSI A (LOT BASED) ---
            # Urutkan berdasarkan 'lot_id asc'.
            # Asumsi: Lot ID yang lebih kecil dibuat lebih dulu (Tua).
            # Jika ingin FEFO (Expired), ganti order='removal_date asc, lot_id asc'
            quants = self.env['stock.quant'].search([
                ('product_id', '=', demand.product_id.id),
                ('owner_id', '=', self.renter_id.id),
                ('location_id.usage', '=', 'internal'),
                ('quantity', '>', 0)
            ], order='lot_id asc, in_date asc')

            for quant in quants:
                if qty_needed <= 0:
                    break
                
                free_qty = quant.quantity - quant.reserved_quantity
                if free_qty <= 0:
                    continue 

                qty_to_take = min(qty_needed, free_qty)

                # PENENTUAN TANGGAL REF (DATE IN)
                # Prioritas Utama: Tanggal Pembuatan Lot (create_date)
                # Ini menjamin tanggal tidak berubah walau barang dipindah rak.
                ref_date = quant.in_date
                if quant.lot_id:
                    ref_date = quant.lot_id.create_date
                
                lines_to_create.append({
                    'guideline_id': self.id,
                    'product_id': demand.product_id.id,
                    'suggested_bin_id': quant.location_id.id,
                    'actual_bin_id': quant.location_id.id, 
                    'lot_id': quant.lot_id.id,  # Tampilkan Lot di Checklist
                    'date_in': ref_date,        # Tanggal Lot (Fixed)
                    'qty_to_pick': qty_to_take,
                    'is_checked': False
                })
                
                qty_needed -= qty_to_take
                qty_allocated_total += qty_to_take 
            
            demand.write({'qty_found': qty_allocated_total})

        self.write({'detail_line_ids': [(0, 0, val) for val in lines_to_create]})
        self.write({'state': 'process'})

    # =========================================================
    # LOGIC 2: VALIDATION WORKFLOW
    # =========================================================
    def action_submit(self):
        self.ensure_one()
        if not self.detail_line_ids:
            raise UserError(_("No picking details generated."))

        for line in self.detail_line_ids:
            if not line.is_checked:
                raise UserError(_("Item %s at %s is not checked yet!") % (line.product_id.name, line.actual_bin_id.name))
            if line.actual_bin_id != line.suggested_bin_id and not line.reason:
                raise UserError(_("Please provide a Reason for changing bin for %s.") % line.product_id.name)
            if line.actual_bin_id != line.suggested_bin_id:
                self._check_actual_stock(line)

        self.write({'state': 'validation'})

    def _check_actual_stock(self, line):
        domain = [
            ('location_id', '=', line.actual_bin_id.id),
            ('product_id', '=', line.product_id.id),
            ('owner_id', '=', self.renter_id.id)
        ]
        # Validasi stok spesifik per Lot agar akurat
        if line.lot_id:
            domain.append(('lot_id', '=', line.lot_id.id))
            
        quants = self.env['stock.quant'].search(domain)
        available = sum(quants.mapped(lambda q: q.quantity - q.reserved_quantity))
        
        if available < line.qty_to_pick:
             raise UserError(_("Bin %s does not have enough FREE stock for Lot %s! Available: %s") % (line.actual_bin_id.name, line.lot_id.name or 'Unknown', available))

    # =========================================================
    # LOGIC 3: APPROVE & CREATE DELIVERY
    # =========================================================
    def action_approve(self):
        self.ensure_one()
        
        if self.detail_line_ids:
            self._create_delivery_order()
        
        has_shortage = any(l.qty_missing > 0 for l in self.demand_line_ids)
        if has_shortage:
            self._create_backorder()

        self.write({'state': 'done'})

    def _create_delivery_order(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        if not warehouse:
             raise UserError(_("No Warehouse found."))
             
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'outgoing'),
            ('warehouse_id', '=', warehouse.id)
        ], limit=1)
        
        if not picking_type:
            raise UserError(_("No Outgoing picking type found."))

        picking_vals = {
            'picking_type_id': picking_type.id,
            'partner_id': self.partner_id.id,
            'origin': self.name,
            'location_id': picking_type.default_location_src_id.id,
            'location_dest_id': self.partner_id.property_stock_customer.id,
            'move_type': 'direct',
            'owner_id': self.renter_id.id,
        }
        picking = self.env['stock.picking'].create(picking_vals)

        for detail in self.detail_line_ids:
            move_vals = {
                'name': detail.product_id.name,
                'product_id': detail.product_id.id,
                'product_uom': detail.product_id.uom_id.id,
                'product_uom_qty': detail.qty_to_pick,
                'picking_id': picking.id,
                'location_id': detail.actual_bin_id.id,
                'location_dest_id': self.partner_id.property_stock_customer.id,
                'restrict_partner_id': self.renter_id.id,
            }
            move = self.env['stock.move'].create(move_vals)
            
            # Confirm & Assign (Ready)
            move._action_confirm()
            move._action_assign()
            
            # Kunci Lot Number di DO agar petugas tidak salah ambil lagi
            if move.move_line_ids:
                vals_to_write = {'qty_done': detail.qty_to_pick}
                if detail.lot_id:
                    vals_to_write['lot_id'] = detail.lot_id.id
                
                move.move_line_ids.write(vals_to_write)

        return picking

    def _create_backorder(self):
        backorder_vals = {
            'renter_id': self.renter_id.id,
            'partner_id': self.partner_id.id,
            'date': fields.Datetime.now(),
            'backorder_id': self.id,
            'state': 'draft',
            'demand_line_ids': []
        }

        created = False
        for line in self.demand_line_ids:
            if line.qty_missing > 0:
                backorder_vals['demand_line_ids'].append((0, 0, {
                    'product_id': line.product_id.id,
                    'qty_needed': line.qty_missing,
                }))
                created = True

        if created:
            new_picking = self.env['picking.guideline'].create(backorder_vals)
            self.message_post(body=_("Backorder created for missing items: %s") % new_picking.name)
            return new_picking

    def action_cancel(self):
        self.write({'state': 'cancel'})

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('picking.guideline') or _('New')
        return super(PickingGuideline, self).create(vals)


# =========================================================
# MODEL: DEMAND LINES
# =========================================================
class PickingGuidelineLine(models.Model):
    _name = 'picking.guideline.line'
    _description = 'Picking Demand Line'

    guideline_id = fields.Many2one('picking.guideline', string='Guideline', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    qty_needed = fields.Float(string='Qty Needed', required=True)
    
    qty_found = fields.Float(string='Found (FIFO)', readonly=True)
    qty_missing = fields.Float(string='Missing (BO)', compute='_compute_missing', store=True)
    
    qty_available_stock = fields.Float(string='Total Free Stock', compute='_compute_availability')
    is_shortage = fields.Boolean(compute='_compute_availability')

    @api.depends('qty_needed', 'qty_found')
    def _compute_missing(self):
        for line in self:
            if line.qty_found > 0:
                line.qty_missing = max(0, line.qty_needed - line.qty_found)
            else:
                line.qty_missing = 0

    @api.depends('product_id', 'guideline_id.renter_id', 'qty_needed')
    def _compute_availability(self):
        for line in self:
            if line.product_id and line.guideline_id.renter_id:
                quants = self.env['stock.quant'].search([
                    ('product_id', '=', line.product_id.id),
                    ('owner_id', '=', line.guideline_id.renter_id.id),
                    ('location_id.usage', '=', 'internal')
                ])
                line.qty_available_stock = sum(quants.mapped(lambda q: q.quantity - q.reserved_quantity))
            else:
                line.qty_available_stock = 0
            
            line.is_shortage = line.qty_available_stock < line.qty_needed


# =========================================================
# MODEL: DETAIL LINES
# =========================================================
class PickingGuidelineDetail(models.Model):
    _name = 'picking.guideline.detail'
    _description = 'Picking Instruction Detail'
    _order = 'suggested_bin_id, id'

    guideline_id = fields.Many2one('picking.guideline', string='Guideline', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    
    suggested_bin_id = fields.Many2one('stock.location', string='Suggested Bin', readonly=True)
    actual_bin_id = fields.Many2one('stock.location', string='Actual Bin', 
                                    domain="[('x_is_bin','=',True)]") 
    
    # LOT INFO
    lot_id = fields.Many2one('stock.lot', string='Lot/Serial', readonly=True)

    # TANGGAL REF (STABIL)
    date_in = fields.Datetime(string='Ref. Date (Lot)', readonly=True, help="Tanggal Pembuatan Lot")
    
    qty_to_pick = fields.Float(string='Pick Qty', readonly=True)
    
    is_checked = fields.Boolean(string='Done', default=False)
    reason = fields.Char(string='Reason (If Changed)')
    
    is_deviated = fields.Boolean(compute='_compute_deviated')

    @api.depends('suggested_bin_id', 'actual_bin_id')
    def _compute_deviated(self):
        for rec in self:
            rec.is_deviated = (rec.suggested_bin_id != rec.actual_bin_id)