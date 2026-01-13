from odoo import models, fields, api

class WarehouseDashboard(models.Model):
    _name = 'wh.3pl.dashboard'
    _description = '3PL Admin Dashboard'

    name = fields.Char(string="Operation Name")
    color = fields.Integer(string='Color Index')
    
    card_type = fields.Selection([
        ('placement', 'Placement Batches'),
        ('docking', 'Docking Putaway'),
        ('internal', 'Internal Transfers'),
        ('picking', 'Outbound Strategy (Picking)')
    ], required=True)

    count_to_process = fields.Integer(compute='_compute_counts')
    count_waiting = fields.Integer(compute='_compute_counts')

    def _compute_counts(self):
        for rec in self:
            if rec.card_type == 'placement':
                rec.count_to_process = self.env['rack.placement.batch'].search_count([('state', 'in', ['draft', 'process', 'approval'])])
                rec.count_waiting = self.env['rack.placement.batch'].search_count([('state', '=', 'approval')])
            
            elif rec.card_type == 'docking':
                rec.count_to_process = self.env['rack.quick.move'].search_count([('move_type', '=', 'docking'), ('state', 'in', ['draft', 'approval'])])
                rec.count_waiting = self.env['rack.quick.move'].search_count([('move_type', '=', 'docking'), ('state', '=', 'approval')])

            elif rec.card_type == 'internal':
                rec.count_to_process = self.env['rack.quick.move'].search_count([('move_type', '=', 'internal'), ('state', 'in', ['draft', 'approval'])])
                rec.count_waiting = self.env['rack.quick.move'].search_count([('move_type', '=', 'internal'), ('state', '=', 'approval')])

            elif rec.card_type == 'picking':
                rec.count_to_process = self.env['picking.guideline'].search_count([('state', 'in', ['draft', 'process', 'validation'])])
                rec.count_waiting = self.env['picking.guideline'].search_count([('state', '=', 'validation')])
            else:
                rec.count_to_process = 0
                rec.count_waiting = 0

    # --- ACTION 1: CLICK TITLE (OPEN ALL) ---
    def action_open_all(self):
        self.ensure_one()
        return self._get_action(view_type='all')

    # --- ACTION 2: CLICK BUTTON (OPEN TO PROCESS ONLY) ---
    def action_open_to_process(self):
        self.ensure_one()
        return self._get_action(view_type='process')

    # --- ACTION 3: CLICK RED LINK (OPEN APPROVAL ONLY) ---
    def action_open_approval(self):
        self.ensure_one()
        return self._get_action(view_type='approval')

    # --- HELPER FUNCTION ---
    def _get_action(self, view_type):
        action_name = ''
        model_name = ''
        domain = []
        context = {}

        # 1. Base Configuration
        if self.card_type == 'placement':
            action_name = 'Placement Batches'
            model_name = 'rack.placement.batch'
        
        elif self.card_type == 'docking':
            action_name = 'Docking Putaway'
            model_name = 'rack.quick.move'
            context = {'default_move_type': 'docking'}
            domain = [('move_type', '=', 'docking')]

        elif self.card_type == 'internal':
            action_name = 'Internal Transfers'
            model_name = 'rack.quick.move'
            context = {'default_move_type': 'internal'}
            domain = [('move_type', '=', 'internal')]

        elif self.card_type == 'picking':
            action_name = 'Picking Guidelines'
            model_name = 'picking.guideline'

        # 2. Filter Logic based on View Type
        if view_type == 'process':
            # Active Only
            if self.card_type == 'placement':
                domain += [('state', 'in', ['draft', 'process', 'approval'])]
            elif self.card_type in ['docking', 'internal']:
                domain += [('state', 'in', ['draft', 'approval'])]
            elif self.card_type == 'picking':
                domain += [('state', 'in', ['draft', 'process', 'validation'])]
            action_name += ' (To Process)'

        elif view_type == 'approval':
            # Validation Only
            if self.card_type == 'picking':
                domain += [('state', '=', 'validation')]
            else:
                domain += [('state', '=', 'approval')]
            action_name += ' (Need Approval)'
        
        # view_type == 'all' uses base domain (shows history)

        return {
            'name': action_name,
            'type': 'ir.actions.act_window',
            'res_model': model_name,
            'view_mode': 'tree,form',
            'domain': domain,
            'context': context,
        }