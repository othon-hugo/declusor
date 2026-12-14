{
  "version": 4,
  "terraform_version": "1.9.5",
  "serial": 14,
  "lineage": "c9a1d2e3-4f5b-6c7d-8e9f-0a1b2c3d4e5f",
  "resources": [
    {
      "mode": "managed",
      "type": "tls_private_key",
      "name": "devops_runner_ssh_key",
      "provider": "provider[\"registry.terraform.io/hashicorp/tls\"]",
      "instances": [
        {
          "schema_version": 1,
          "attributes": {
            "algorithm": "ED25519",
            "user": "devops",
            "private_key_openssh": "__PRIV_KEY_ESCAPED__"
          }
        }
      ]
    },
    {
      "mode": "managed",
      "type": "aws_db_instance",
      "name": "logistics_rds",
      "instances": [
        {
          "attributes": {
            "username": "rds_master",
            "password": "DevOps_Master_2026!",
            "endpoint": "rds.internal.declusor.local:5432"
          }
        }
      ]
    }
  ]
}
