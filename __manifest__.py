{
    'name': "RockInvest Repair Management",

    'summary': "Repair Request and Workflow Extension for Repair Module",

    'description': """
RockInvest Repair Management Module

Built for enterprise-level repair workflow management.
    """,

    'author': "RockInvest",
    'website': "https://www.rockinvest.com",

    'category': 'Operations/Repair',
    'version': '1.0',

    # ✅ DEPENDENCIES (CORRECT)
    'depends': [
        'base',
        'mail',
        'fleet',
        'repair',
        'purchase',
        'stock',
    ],

    # ✅ DATA FILES (ORDER MATTERS)
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',   # must load first
        'views/menu.xml',
        'data/sequence.xml',
        'data/dashboard_data.xml',
        'views/repair_request_views.xml',
        'views/repair_dashboard_views.xml',
        'views/Breakdown_Report.xml',
        'views/repair_order_views.xml',
        'views/repair_assistance_views.xml',
        'views/menu.xml',
    ],

    'demo': [],


    'installable': True,
    'application': True,
}