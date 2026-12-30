# OG AI Center Billing and Refund Rules

Version: v0.3  
Effective Date: May 19, 2026  
Operator: Yinyuan Xinghe (Suzhou) Information Technology Co., Ltd.  
Official Email: notes@og.tech

## 1. Scope

These rules apply to account balance top-ups, balance consumption, subscription charges, billing inquiries, refund requests, and related fund ledger processing on the OG AI Center platform.

These rules form part of the [User Service Agreement](user-service-agreement.md). By clicking top up, pay, subscribe, renew, or continuing to use paid services, the user agrees to these rules.

## 2. Top-ups and Balance

1. The platform currently mainly supports online top-ups through Alipay. Available payment methods, minimum top-up amounts, crediting time, and payment limits are subject to what is shown on the page.
2. After a successful top-up, the amount is credited to the user's account balance or the organization account balance, and may only be used to purchase or consume platform services.
3. Balance is not a bank deposit, prepaid card, e-wallet, or freely transferable asset. It cannot be transferred, withdrawn, or resold.
4. Crediting may be delayed due to payment-channel callbacks, network conditions, risk control, or system processing. Users may contact the platform with the order number for verification.

## 3. Billing and Charges

1. The platform may bill by tokens, request count, tasks, duration, package plans, or other methods shown on the page.
2. Specific prices, models, quotas, multipliers, discounts, and billing units are subject to the platform page, order page, model prices, backend configuration, API responses, and billing records.
3. The platform may pre-deduct balance or quota before a request starts, and settle based on actual usage after the request is completed, with over-deductions returned and under-deductions supplemented.
4. Users are responsible for safeguarding API Keys and setting reasonable quotas, rate limits, model allowlists, IP allowlists, and expiration times. Consumption caused by API Key leakage, misuse, or downstream application calls is borne by the user.

## 4. Subscription Charges

1. The price, period, benefits, quota, model scope, RPM limits, and auto-renewal status of subscription plans are subject to the page display and order confirmation.
2. After the user confirms a subscription, the platform will deduct the corresponding fee from the account or organization balance and activate the benefits for the corresponding period.
3. If auto-renewal is enabled, the platform will deduct fees from the balance before or at expiration according to page prompts and user confirmation. Insufficient balance may cause renewal failure, subscription expiration, or benefit downgrade.
4. Activated subscription benefits generally cannot be converted to cash, split, transferred, or refunded, unless otherwise required by law or expressly agreed by the platform.

## 5. Refund Rules

### 5.1 Currently Supported Refund Method

1. The current version only supports paid Alipay top-up orders being refunded to the original payment path after platform review and subject to the payment channel's capability.
2. When a refund is executed, the platform will deduct the same amount from the user's account balance or organization balance. If the balance is insufficient to cover the refund amount, the platform may be unable to perform the original-path refund.
3. When applying for a refund, users should provide the order number, payment voucher, refund reason, account information, and required identity verification materials.
4. Refund arrival time, failure handling, fees, and channel limits are subject to Alipay, bank, or other payment-channel rules.

### 5.2 Cases Generally Not Eligible for Refund

1. Model calls, tokens, requests, tasks, duration, or other service usage that has actually been consumed.
2. Subscription plan benefits that have been activated or used.
3. Consumption caused by user input, parameters, business logic, networks, devices, downstream applications, API Key leakage, or misuse.
4. Dissatisfaction with AI output quality, accuracy, style, speed, business results, or subjective experience when the service has actually been completed.
5. Non-cash benefits such as promotional gifts, invite rewards, compensation credits, test credits, or coupons.
6. Losses caused by user violation of agreements, laws or regulations, service abuse, platform attacks, bypassing restrictions, or refusal of service by upstream suppliers.
7. Service restrictions, blocking, suspension, termination, or consumption caused by users inputting illegal content, submitting personal or sensitive information without authorization, removing or bypassing AI-generated content labels, watermarks, content-safety mechanisms, or otherwise violating platform compliance requirements.

### 5.3 Platform Errors and Special Handling

If duplicate charges, obvious overcharges, uncredited top-ups, unreleased pre-deductions, or other billing errors confirmed by the platform are caused by platform system errors, the platform will verify and handle them through original-path refund, balance return, manual adjustment, or other reasonable methods.

## 6. Billing Disputes and Invoices

1. If users find abnormal orders, balances, usage, deductions, or refunds, they should contact the platform through the website footer, in-app tickets, order page, or official email notes@og.tech in a timely manner, and provide the order number, request ID, time range, model, screenshots, or log description.
2. The platform will verify the issue using payment-channel records, usage logs, price snapshots, account ledgers, upstream bills, and system logs.
3. If a refund occurs for an invoiced order, the user should cooperate in voiding, red-invoicing, or returning the invoice according to applicable tax rules.

## 7. Issue Handling

For billing, refund, and invoice issues, users may contact the platform through the website footer, in-app tickets, order page, or official email notes@og.tech. To support verification, please keep and provide the order number, payment voucher, account information, and issue description.
