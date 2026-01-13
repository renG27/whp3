# -*- coding: utf-8 -*-
{
    'name': "Warehouse System Management (3PL)",
    'summary': "Manage Racks, Bins, Renters, and Placement Batches",
    'description': """
        3PL Warehouse Management System
        - Strict Hierarchy: Rack (View) vs Bin (Internal)
        - Renter Management
        - Placement Batches with Approval Workflow
        - Docking Area Management
    """,
    'author': "DPS-2025",
    'category': 'Inventory/Warehouse',
    'version': '16.0.1.0.0',
    'depends': ['base', 'stock', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/warehouse_dashboard_data.xml',   # <--- JANGAN LUPA INI
        'views/warehouse_renter_views.xml',
        'views/stock_location_views.xml',
        'views/stock_warehouse_views.xml',
        'views/rack_placement_batch_views.xml',
        'views/rack_quick_move_views.xml',
        'views/warehouse_dashboard_views.xml', # <--- DAN INI
        'wizard/rack_split_wizard_views.xml',
        'report/rack_placement_report.xml',
        'views/picking_guideline_views.xml',
        'wizard/wizard_view.xml',
        'views/stock_picking_views.xml',
        'wizard/storage_report_wizard_views.xml',
        'report/storage_report_template.xml',
        'views/menus.xml',
    ],
    'application': True,
    'license': 'LGPL-3',
}