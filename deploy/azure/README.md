# Azure reference (not deployed)

`main.bicep` sketches Container Apps (API internal, UI external), PostgreSQL Flexible Server, a Log Analytics workspace,
and a managed identity on the API. It is a reference only. In this build it was **not deployed and not validated with
`az bicep build` against a subscription**, and Azure OpenAI was **not called live**.

Before real use: move `dbPassword` into Key Vault, replace the password login with Entra authentication, attach the
Azure OpenAI role assignment to the API identity, and set `openAiAccountName` to wire the `azure` planner.
