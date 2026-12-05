---
title: Account and Access FAQ
category: faq
---

# Account and Access FAQ

## Who can create users?

Managers create sales representative and retailer accounts. Public sign-up creates a
retailer account only. Manager accounts are provisioned by operations and are never
created from the public sign-up form.

## I forgot my password

Use "Forgot password" on the login page. A short-lived reset link is issued and expires
after 30 minutes. Administrator support can also issue a reset link for a verified
account.

## Why can I not see another retailer's data?

Every API request is scoped by the signed-in user's role. Retailer accounts only see
their own profile, orders, and sales history. Sales representatives see only assigned
retailers. Managers see the whole business.

## Which agents can I use?

- Managers: all five agents, including pricing and routing.
- Sales representatives: forecasting, inventory, routing, and retailer support.
- Retailers: the retailer agent only.

If you request an agent your role cannot use, the request is rejected before any data is
read or changed.
