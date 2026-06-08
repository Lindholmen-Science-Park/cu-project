# DNS Cutover Prep

This PoC uses CloudFront in front of the landing page. CloudFront custom domains require an ACM certificate in `us-east-1`, even though the GPU workers run in `eu-north-1`.

## Current Hostnames

- Primary: `accesscity.io`
- Redirect or alias candidate: `www.accesscity.io`
- Current CloudFront fallback: read from `terraform output -raw landing_page_dns_target`

The first Terraform apply should only request the certificate:

```bash
terraform apply
terraform output -json landing_page_acm_validation_records
```

Send the validation records to the DNS administrator. Keep `attach_landing_page_custom_domain = false` until the certificate status is `ISSUED`.

## Current AWS Values

ACM certificate:

```text
arn:aws:acm:us-east-1:208107894154:certificate/f7ee5891-f442-4b85-ae35-02626eec8169
```

DNS validation records to send first:

```text
accesscity.io
Type:  CNAME
Name:  _bb480989d899a186eed73cdb2ba78f5b.accesscity.io.
Value: _1aa5acce6a2a008aaf4f8f81a34e0f80.jkddzztszm.acm-validations.aws.

www.accesscity.io
Type:  CNAME
Name:  _f49faa612c81c879d21bdd3ed202162d.www.accesscity.io.
Value: _40da57cdcb083cfa7a20d5a20fad9fb8.jkddzztszm.acm-validations.aws.
```

Final CloudFront DNS target after the certificate is issued and attached:

```text
CloudFront domain: d3adttcghg2o32.cloudfront.net
CloudFront zone id: Z2FDTNDATAQYW2
accesscity.io: ALIAS/ANAME or Route53 A/AAAA alias
www.accesscity.io: CNAME to d3adttcghg2o32.cloudfront.net
```

## Peter Email Draft

Hi Peter,

Could you help us connect `accesscity.io` to the AWS CloudFront distribution for the AccessCity pixel streaming PoC?

First we need DNS validation for the AWS certificate. Please add the following CNAME records exactly as provided by AWS:

```text
accesscity.io
Type:  CNAME
Name:  _bb480989d899a186eed73cdb2ba78f5b.accesscity.io.
Value: _1aa5acce6a2a008aaf4f8f81a34e0f80.jkddzztszm.acm-validations.aws.

www.accesscity.io
Type:  CNAME
Name:  _f49faa612c81c879d21bdd3ed202162d.www.accesscity.io.
Value: _40da57cdcb083cfa7a20d5a20fad9fb8.jkddzztszm.acm-validations.aws.
```

After AWS shows the certificate as issued, I will attach `accesscity.io` and `www.accesscity.io` to CloudFront. Then please point the public DNS records to this CloudFront target:

```text
CloudFront domain: d3adttcghg2o32.cloudfront.net
CloudFront zone id: Z2FDTNDATAQYW2
accesscity.io: ALIAS/ANAME or Route53 A/AAAA alias
www.accesscity.io: CNAME to d3adttcghg2o32.cloudfront.net
```

For the apex domain `accesscity.io`, please use ALIAS/ANAME if your DNS provider supports it. For `www.accesscity.io`, a normal CNAME to the CloudFront domain is fine. A low temporary TTL such as 300 seconds would be helpful during the cutover.

Best,
Aki

## Cutover Steps

1. Apply Terraform with `create_landing_page_acm_certificate = true` and `attach_landing_page_custom_domain = false`.
2. Send `landing_page_acm_validation_records` to Peter.
3. Wait until the ACM certificate is `ISSUED` in `us-east-1`.
4. Set `attach_landing_page_custom_domain = true`.
5. Apply Terraform again so CloudFront receives `accesscity.io` and `www.accesscity.io` as aliases.
6. Send `landing_page_dns_target` to Peter for the final DNS records.
7. Test `https://accesscity.io` and `https://www.accesscity.io`.
