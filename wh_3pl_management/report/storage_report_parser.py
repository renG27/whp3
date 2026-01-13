import logging
from odoo import models, api

_logger = logging.getLogger(__name__)

class StorageReportParser(models.AbstractModel):
    _name = 'report.wh_3pl_management.report_storage_template'
    _description = 'Storage Availability Report Parser'

    @api.model
    def _get_report_values(self, docids, data=None):
        renter_id = data.get('renter_id')
        
        # 1. Cari Lokasi
        domain = [('usage', '=', 'internal'), ('x_is_bin', '=', True)]
        if renter_id:
            domain += [('x_bin_renter_id', '=', renter_id)]
            
        locations = self.env['stock.location'].search(domain, order='x_bin_renter_id, location_id, name')
        
        temp_groups = {}
        # Ambil Base URL (Opsional, tapi controller relatif path sudah cukup)
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')

        for loc in locations:
            renter_name = loc.x_bin_renter_id.name or "Unknown / Public"
            
            if renter_name not in temp_groups:
                temp_groups[renter_name] = {
                    'locations': [],
                    'total_max': 0.0,
                    'total_used': 0.0
                }

            # Ambil Stock
            quants = self.env['stock.quant'].search([
                ('location_id', '=', loc.id),
                ('quantity', '>', 0)
            ])

            # Statistik
            max_cap = loc.x_max_capacity
            used_cap = loc.x_current_stock 
            free_cap = max_cap - used_cap
            
            temp_groups[renter_name]['total_max'] += max_cap
            temp_groups[renter_name]['total_used'] += used_cap

            products_list = []
            
            for q in quants:
                # --- UPDATE DI SINI ---
                # Kita arahkan ke Controller yang baru kita buat
                # Format: /3pl/check_history/<quant_id>
                history_url = f"{base_url}/3pl/check_history/{q.id}"
                
                products_list.append({
                    'product_name': q.product_id.display_name,
                    'qty': q.quantity,
                    'history_link': history_url
                })

            if not products_list:
                products_list.append({'product_name': '-', 'qty': 0, 'history_link': '#'})

            temp_groups[renter_name]['locations'].append({
                'rack_name': loc.location_id.name,
                'bin_name': loc.name,
                'max_cap': max_cap,
                'used_cap': used_cap,
                'free_cap': free_cap,
                'products': products_list,
                'rowspan': len(products_list)
            })

        # Final Formatting
        report_data = []
        for r_name, r_data in temp_groups.items():
            t_max = r_data['total_max']
            t_used = r_data['total_used']
            t_free = t_max - t_used
            t_occ = (t_used / t_max * 100) if t_max > 0 else 0.0
            
            report_data.append({
                'renter_name': r_name,
                'locations': r_data['locations'],
                'summary': {
                    'max': t_max,
                    'used': t_used,
                    'free': t_free,
                    'occupancy': t_occ
                }
            })

        return {
            'doc_ids': docids,
            'doc_model': 'storage.report.wizard',
            'data': data,
            'report_data': report_data,
        }