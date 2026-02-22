# Quickstart Guide: Gold Tier AI Employee

## Overview
This guide provides instructions for setting up and running the Gold Tier AI Employee system. The system automates core business operations including client communications, invoicing, payments, social media marketing, subscription management, and accounting functions.

## Prerequisites

### System Requirements
- **Operating System**: Linux/macOS (Windows with WSL2 supported)
- **Python**: 3.11 or higher
- **Node.js**: 18.x or higher (for MCP integration)
- **Disk Space**: 10 GB free space for vault storage
- **Memory**: 4 GB RAM minimum, 8 GB recommended
- **Network**: Internet access for external API integrations

### External Dependencies
- **Odoo ERP**: Instance with API access configured
- **Payment Gateway**: API credentials for Stripe/PayPal/Square
- **Social Media Accounts**: Business accounts with API access
- **Email Service**: SMTP configuration for email communications
- **Cloud Storage**: Optional backup storage configuration

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com/your-org/gold-tier-ai-employee.git
cd gold-tier-ai-employee
```

### 2. Set Up Python Environment
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Create a `.env` file in the project root:

```bash
# Odoo API Configuration
ODOO_URL=https://your-odoo-instance.com
ODOO_API_KEY=your_odoo_api_key_here
ODOO_DATABASE=your_database_name

# Payment Gateway Configuration
STRIPE_API_KEY=your_stripe_api_key
PAYPAL_CLIENT_ID=your_paypal_client_id
PAYPAL_SECRET=your_paypal_secret

# Social Media API Keys
TWITTER_BEARER_TOKEN=your_twitter_bearer_token
FACEBOOK_ACCESS_TOKEN=your_facebook_access_token
LINKEDIN_ACCESS_TOKEN=your_linkedin_access_token

# Email Configuration
SMTP_HOST=smtp.your-email-provider.com
SMTP_PORT=587
SMTP_USERNAME=your_smtp_username
SMTP_PASSWORD=your_smtp_password
EMAIL_FROM_ADDRESS=ai-employee@yourcompany.com

# Security Configuration
ENCRYPTION_KEY=your_32_character_encryption_key
SECRET_KEY=your_django_secret_key

# Vault Configuration
VAULT_PATH=./vault
AUDIT_LOG_PATH=./vault/audit_logs

# Rate Limits and Performance
MAX_CONCURRENT_OPERATIONS=10
API_RATE_LIMIT=100
MEMORY_LIMIT_MB=2048
OPERATION_TIMEOUT_MINUTES=60
```

### 4. Initialize Vault Directory
```bash
# Create vault directory structure
mkdir -p vault/{financials,communications,subscriptions,audit_logs}
mkdir -p vault/financials/{invoices,payments,reconciliation}
mkdir -p vault/financials/invoices/{draft,sent,paid,overdue,cancelled}
mkdir -p vault/financials/payments/{pending,processing,completed,failed,refunded,cancelled}
mkdir -p vault/financials/reconciliation/{daily,monthly,reports}
mkdir -p vault/communications/{emails,social_media,client_records}
mkdir -p vault/communications/emails/{incoming,outgoing,archived,escalated}
mkdir -p vault/communications/social_media/{posts,comments,mentions,engagements}
mkdir -p vault/communications/client_records/{active,inactive,sensitive}
mkdir -p vault/subscriptions/{active,trial,suspended,cancelled,billing}
mkdir -p vault/subscriptions/billing/{pending,successful,failed,adjustments}
mkdir -p vault/audit_logs/{daily,weekly,critical,security}
```

### 5. Set Up MCP Integration
```bash
# Install Claude Code CLI if not already installed
npm install -g @anthropic-ai/claude-code-cli

# Configure MCP server for Gold Tier AI Employee
mkdir -p .claude/mcp
```

## Configuration

### 1. Financial Governance Settings
Configure approval thresholds in the configuration:

```python
# config/financial_governance.py
FINANCIAL_THRESHOLDS = {
    'standard_operations': {'min': 0, 'max': 500, 'approval_required': False},
    'medium_transactions': {'min': 500, 'max': 5000, 'approval_required': True, 'level': 'supervisor'},
    'high_value': {'min': 5000, 'approval_required': True, 'level': 'executive'},
    'exception_cases': {'min': 0, 'approval_required': True, 'level': 'ceo'}
}

FRAUD_TRIGGERS = {
    'high_value_threshold': 10000,
    'frequency_limit_per_minute': 10,
    'cumulative_daily_limit': 50000
}
```

### 2. Social Media Governance Settings
Configure social media policies:

```python
# config/social_media_governance.py
SOCIAL_MEDIA_POLICIES = {
    'tone_guidelines': {
        'professional': True,
        'positive': True,
        'consistent': True,
        'authentic': True
    },
    'rate_limits': {
        'facebook': {'posts_per_day': 5, 'likes_comments_per_hour': 50},
        'twitter': {'posts_per_day': 25, 'likes_comments_per_hour': 50},
        'linkedin': {'posts_per_day': 3, 'likes_comments_per_hour': 50},
        'instagram': {'posts_per_day': 3, 'likes_comments_per_hour': 50}
    },
    'content_categories': {
        'approved': ['product_updates', 'industry_insights', 'company_news'],
        'review_required': ['promotional_offers', 'partnerships', 'testimonials'],
        'prohibited': ['political_statements', 'controversial_opinions', 'unverified_claims']
    }
}
```

### 3. Operational Mode Settings
Configure operational modes:

```python
# config/operational_modes.py
OPERATIONAL_MODES = {
    'NORMAL': {
        'automation_level': 'full',
        'approval_threshold': 'standard',
        'monitoring_frequency': 'normal',
        'uptime_target': '99.9%'
    },
    'DEGRADED': {
        'automation_level': 'minimal',
        'approval_threshold': 'enhanced',
        'monitoring_frequency': 'high',
        'focus_areas': ['payments', 'critical_communications', 'security']
    },
    'SAFE_MODE': {
        'automation_level': 'none',
        'approval_threshold': 'manual_for_all',
        'monitoring_frequency': 'maximum',
        'allowed_operations': ['critical_alerts', 'security_monitoring']
    },
    'PAUSED': {
        'automation_level': 'none',
        'approval_threshold': 'manual_for_all',
        'monitoring_frequency': 'minimum',
        'status': 'monitoring_only'
    },
    'RECOVERY': {
        'automation_level': 'gradual_restoration',
        'approval_threshold': 'enhanced_verification',
        'monitoring_frequency': 'high',
        'verification_steps': ['data_integrity', 'system_health', 'functionality_check']
    }
}
```

## Running the System

### 1. Start the Main Process
```bash
# Activate virtual environment
source venv/bin/activate

# Run the main AI employee process
python src/main.py
```

### 2. Run with Specific Configuration
```bash
# Run with verbose logging
python src/main.py --verbose --mode NORMAL

# Run with specific operational mode
python src/main.py --mode SAFE_MODE

# Run with dry-run mode (no actual operations)
python src/main.py --dry-run
```

### 3. MCP Server Setup
```bash
# Start the MCP server for Claude integration
cd .claude/mcp
python mcp_server.py
```

## Core Operations

### Client Communications
The system monitors and manages client communications:
- Monitors incoming emails and social media mentions
- Routes communications based on category and priority
- Generates appropriate responses following brand guidelines
- Escalates high-priority issues to human operators

### Invoicing & Payments
Automated invoice generation and payment processing:
- Creates invoices based on subscription cycles or manual input
- Sends payment reminders for overdue invoices
- Processes payments through integrated gateways
- Reconciles payments with Odoo ERP system

### Social Media Marketing
Manages social media presence:
- Posts scheduled content following rate limits
- Responds to comments and mentions appropriately
- Monitors brand mentions and engagement
- Reports on social media performance metrics

### Subscription Management
Handles subscription lifecycle:
- Manages trial-to-paid conversions
- Processes recurring billing events
- Handles cancellations and suspensions
- Tracks subscription analytics and churn

### Accounting Integration
Maintains financial records:
- Syncs with Odoo ERP for authoritative records
- Generates reconciliation reports
- Tracks financial KPIs and metrics
- Ensures compliance with financial regulations

## Monitoring and Management

### Dashboard Access
Access the management dashboard at:
```
http://localhost:8080/dashboard
```

### Log Monitoring
Monitor system logs:
```bash
# View real-time logs
tail -f vault/audit_logs/daily/$(date +%Y-%m-%d).log

# View critical events
grep "CRITICAL\|ERROR" vault/audit_logs/critical/$(date +%Y-%m-%d).log
```

### Health Checks
Check system health:
```bash
# Health check endpoint
curl http://localhost:8080/health

# Performance metrics
curl http://localhost:8080/metrics
```

## Troubleshooting

### Common Issues

#### API Connection Problems
- Verify API credentials in `.env` file
- Check network connectivity to external services
- Review rate limit configurations

#### File Permission Errors
- Ensure vault directory has proper read/write permissions
- Verify encryption key format and length
- Check that vault directory structure matches specification

#### Database Sync Issues
- Verify Odoo ERP connection settings
- Check schema compatibility between vault and Odoo
- Review bidirectional sync configuration

### Emergency Procedures

#### Emergency Shutdown
```bash
# Immediate shutdown via command
python src/main.py --emergency-shutdown

# Or send SIGTERM to the process
kill -TERM <process_id>
```

#### Mode Switching
```bash
# Switch to safe mode immediately
curl -X POST http://localhost:8080/api/mode -d '{"mode": "SAFE_MODE"}'

# Switch to paused mode
curl -X POST http://localhost:8080/api/mode -d '{"mode": "PAUSED"}'
```

## Security Best Practices

### Secrets Management
- Never commit `.env` files to version control
- Rotate API keys and encryption keys monthly
- Use different keys for development and production
- Monitor access to sensitive configuration files

### Audit Trail
- Regularly review audit logs for suspicious activity
- Set up alerts for critical security events
- Maintain log retention according to compliance requirements
- Ensure audit logs are tamper-evident

### Access Control
- Implement role-based access control for system interfaces
- Use multi-factor authentication for administrative access
- Regularly review and update access permissions
- Log all administrative actions for accountability

## Performance Tuning

### Resource Optimization
- Monitor memory usage and adjust limits as needed
- Tune concurrent operation limits based on system capacity
- Optimize API call batching to reduce external service load
- Implement caching for frequently accessed data

### Scaling Considerations
- The system supports horizontal scaling through multiple workers
- Queue-based processing handles high-volume operations
- Database connections are pooled for efficiency
- External API calls are rate-limited to prevent throttling

## Updating the System

### Regular Updates
```bash
# Pull latest changes
git pull origin main

# Update dependencies
pip install -r requirements.txt

# Run migration scripts if needed
python manage.py migrate

# Restart the service
sudo systemctl restart gold-tier-ai-employee
```

### Backup Before Updates
Always backup the vault directory before updates:
```bash
tar -czf vault-backup-$(date +%Y%m%d-%H%M%S).tar.gz vault/
```

## Support and Maintenance

### Regular Maintenance Tasks
- Weekly: Review audit logs and performance metrics
- Monthly: Rotate encryption keys and API credentials
- Quarterly: Perform comprehensive system audit
- Annually: Review and update compliance policies

### Getting Help
- Documentation: [docs.gold-tier-ai.com](http://docs.gold-tier-ai.com)
- Support: support@yourcompany.com
- Emergency: emergency@yourcompany.com (24/7)
- Community: [community forum link]

## Next Steps

1. Complete initial setup and configuration
2. Run the system in SAFE_MODE initially to verify configuration
3. Gradually transition to NORMAL mode after verifying operations
4. Monitor system performance and adjust configuration as needed
5. Implement monitoring and alerting for production use