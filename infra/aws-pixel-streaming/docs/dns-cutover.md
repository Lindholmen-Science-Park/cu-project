# DNS Cutover Prep

This PoC uses CloudFront in front of the landing page. CloudFront custom domains require an ACM certificate in `us-east-1`, even though the GPU workers run in `eu-north-1`.

## Current Hostnames

- Primary: `accesscity.cu-project.eu`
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
arn:aws:acm:us-east-1:208107894154:certificate/36e162bb-dff4-449e-91f7-720d49185dc7
```

DNS validation records to send first:

```text
accesscity.cu-project.eu
Type:  CNAME
Name:  _5032b59fde1ca06df2f7f21bcdf6ce94.accesscity.cu-project.eu.
Value: _525d43972e27dd7a4c74d6f2ed0c223a.jkddzztszm.acm-validations.aws.
```

Final CloudFront DNS target after the certificate is issued and attached:

```text
CloudFront domain: d3adttcghg2o32.cloudfront.net
CloudFront zone id: Z2FDTNDATAQYW2
accesscity.cu-project.eu: CNAME to d3adttcghg2o32.cloudfront.net
```

## Peter Email Draft

Hi Peter,

Could you help us connect `accesscity.cu-project.eu` to the AWS CloudFront distribution for the AccessCity pixel streaming PoC?

First we need DNS validation for the AWS certificate. Please add the following CNAME records exactly as provided by AWS:

```text
accesscity.cu-project.eu
Type:  CNAME
Name:  _5032b59fde1ca06df2f7f21bcdf6ce94.accesscity.cu-project.eu.
Value: _525d43972e27dd7a4c74d6f2ed0c223a.jkddzztszm.acm-validations.aws.
```

After AWS shows the certificate as issued, I will attach `accesscity.cu-project.eu` to CloudFront. To keep this to one DNS request, please also add the final public DNS record now:

```text
CloudFront domain: d3adttcghg2o32.cloudfront.net
CloudFront zone id: Z2FDTNDATAQYW2
accesscity.cu-project.eu: CNAME to d3adttcghg2o32.cloudfront.net
```

A low temporary TTL such as 300 seconds would be helpful during the cutover. The URL may not work immediately after the CNAME is added; I still need to attach the issued certificate to CloudFront once AWS sees the validation record.

Best,
Aki

## Cutover Steps

1. Apply Terraform with `create_landing_page_acm_certificate = true` and `attach_landing_page_custom_domain = false`.
2. Send `landing_page_acm_validation_records` and the final `landing_page_dns_target` CNAME to Peter in one message.
3. Wait until the ACM certificate is `ISSUED` in `us-east-1`.
4. Set `attach_landing_page_custom_domain = true`.
5. Apply Terraform again so CloudFront receives `accesscity.cu-project.eu` as an alias.
6. Test `https://accesscity.cu-project.eu`.
