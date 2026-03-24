# Look up the existing Route 53 hosted zone for the root domain.
# The zone must already exist — Terraform does not create it.
data "aws_route53_zone" "main" {
  name         = var.domain_name
  private_zone = false
}

# ── Route 53 Records ──────────────────────────────────────────────────────────

# app.example.com → ALB
resource "aws_route53_record" "app" {
  zone_id = data.aws_route53_zone.main.zone_id
  name    = var.app_fqdn
  type    = "A"

  alias {
    name                   = var.app_alb_dns_name
    zone_id                = var.app_alb_hosted_zone_id
    evaluate_target_health = true
  }
}
