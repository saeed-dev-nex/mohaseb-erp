"""API views, split by domain (stage 3).

This package replaces the former single ``api/views.py`` module. Every name
the URL configuration (or older code) imported from ``api.views`` is
re-exported here, so no import paths changed.
"""

from .common import IsManagerOrAdmin, IsSuperuser, database_revision
from .customers import CustomerViewSet
from .catalog import ServicePackageViewSet, ServiceViewSet, VehicleTypeViewSet
from .invoices import InvoiceViewSet
from .documents import DocumentViewSet
from .chat import ChatMessageViewSet
from .finance import ChequeViewSet, ExpenseCategoryViewSet, ExpenseViewSet
from .settings_admin import (
    BusinessProfileViewSet, InvoiceSettingsViewSet, SocialNetworkViewSet, WelcomeSettingsViewSet,
)
from .backup import BackupConfigViewSet, BackupViewSet
from .app_update import AppUpdateViewSet
from .businesses import BusinessTemplateListView, BusinessViewSet
from .inventory import (
    InventoryAlertsView, InventorySettingsView, KardexView, ProductCategoryViewSet,
    ProductViewSet, PurchaseInvoiceViewSet, StockAdjustView, StockCountViewSet,
    StockTransferViewSet, WarehouseViewSet,
)
from .payroll import (
    EmploymentProfileViewSet, PayrollPeriodViewSet, PayrollSettingsView,
    PayslipViewSet,
)
from .production import BillOfMaterialsViewSet, ProductionOrderViewSet
from .pos import PosOrderViewSet, RestaurantTableViewSet
from .hr import AttendanceRecordViewSet, LeaveRequestViewSet, WorkShiftViewSet
from .tax import (
    DepreciationRunViewSet, FixedAssetViewSet, MoadianSubmissionViewSet,
    SeasonalReportView, TaxSettingsView, VatReportView,
)
from .setup import (
    SetupConfigureDatabaseView, SetupCreateAdminView,
    SetupProvisionDatabaseView, SetupStatusView, SetupTestDatabaseView,
)
from .accounting import (
    AccountLedgerView, AccountViewSet, BalanceSheetView, ChartSeedView,
    IncomeStatementView, JournalEntryViewSet, TrialBalanceView,
)
from .database_config import DatabaseConfigViewSet
from .management_views import AuditLogViewSet, DashboardViewSet, StaffViewSet, UserViewSet
from .registration import (
    CaptchaView, ChangePasswordView, CheckRegistrationCodeView,
    ForgotPasswordView, LoginOtpRequestView, LoginOtpVerifyView,
    RegistrationCodeViewSet, RegisterView, ResetPasswordView,
    ResendVerificationView, VerifyEmailView,
)

__all__ = [
    'IsManagerOrAdmin', 'IsSuperuser', 'database_revision',
    'CustomerViewSet', 'ServiceViewSet', 'VehicleTypeViewSet', 'InvoiceViewSet',
    'DocumentViewSet', 'ChatMessageViewSet', 'ChequeViewSet', 'ExpenseCategoryViewSet',
    'ExpenseViewSet', 'BusinessProfileViewSet', 'InvoiceSettingsViewSet',
    'SocialNetworkViewSet', 'WelcomeSettingsViewSet', 'BackupConfigViewSet',
    'BackupViewSet', 'DatabaseConfigViewSet', 'AppUpdateViewSet', 'AuditLogViewSet', 'DashboardViewSet', 'StaffViewSet', 'UserViewSet',
    'BusinessViewSet', 'BusinessTemplateListView',
    'AccountViewSet', 'JournalEntryViewSet', 'ChartSeedView',
    'TrialBalanceView', 'AccountLedgerView', 'IncomeStatementView', 'BalanceSheetView',
    'WarehouseViewSet', 'ProductViewSet', 'PurchaseInvoiceViewSet',
    'KardexView', 'StockAdjustView',
    'EmploymentProfileViewSet', 'PayrollPeriodViewSet', 'PayrollSettingsView',
    'PayslipViewSet',
    'TaxSettingsView', 'VatReportView', 'SeasonalReportView',
    'MoadianSubmissionViewSet', 'FixedAssetViewSet', 'DepreciationRunViewSet',
    'SetupStatusView', 'SetupTestDatabaseView', 'SetupConfigureDatabaseView',
    'SetupProvisionDatabaseView', 'SetupCreateAdminView',
    'CaptchaView', 'ChangePasswordView', 'CheckRegistrationCodeView',
    'ForgotPasswordView', 'LoginOtpRequestView', 'LoginOtpVerifyView',
    'RegistrationCodeViewSet', 'RegisterView', 'ResetPasswordView',
    'ResendVerificationView', 'VerifyEmailView',
]
