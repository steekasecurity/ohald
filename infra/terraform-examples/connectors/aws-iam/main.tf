# Least-Privilege AWS IAM Target Connector Policy for Ohlad
# Apply this in each AWS account that Ohlad audits or manages.

variable "enable_write_actions" {
  type        = bool
  default     = false
  description = "Set true to allow Ohlad to deactivate IAM keys, delete console logins, and manage groups."
}

resource "aws_iam_user" "ohlad_connector" {
  name = "ohlad-access-auditor"
}

resource "aws_iam_policy" "ohlad_iam_read" {
  name        = "OhladIAMReadAudit"
  description = "Read-only IAM and AWS Organizations permissions for Ohlad access reviews"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "OhladIAMInventoryRead"
        Effect = "Allow"
        Action = [
          "sts:GetCallerIdentity",
          "iam:ListUsers",
          "iam:GetUser",
          "iam:ListGroups",
          "iam:GetGroup",
          "iam:ListGroupsForUser",
          "iam:ListAttachedUserPolicies",
          "iam:ListAttachedGroupPolicies",
          "iam:ListUserPolicies",
          "iam:GetUserPolicy",
          "iam:GetPolicy",
          "iam:GetPolicyVersion",
          "iam:ListAccessKeys",
          "organizations:ListAccounts"
        ]
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_user_policy_attachment" "attach_read" {
  user       = aws_iam_user.ohlad_connector.name
  policy_arn = aws_iam_policy.ohlad_iam_read.arn
}

resource "aws_iam_policy" "ohlad_iam_write" {
  count       = var.enable_write_actions ? 1 : 0
  name        = "OhladIAMRemediationWrite"
  description = "Optional write permissions for Ohlad group grants and offboarding revocations"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "OhladIAMProvisionAndRevoke"
        Effect = "Allow"
        Action = [
          "iam:AddUserToGroup",
          "iam:RemoveUserFromGroup",
          "iam:AttachUserPolicy",
          "iam:DetachUserPolicy",
          "iam:DeleteUserPolicy",
          "iam:UpdateAccessKey",
          "iam:DeleteLoginProfile"
        ]
        Resource = "arn:aws:iam::*:user/*"
      },
      {
        Sid      = "OhladIAMGroupMembership"
        Effect   = "Allow"
        Action   = ["iam:AddUserToGroup", "iam:RemoveUserFromGroup"]
        Resource = "arn:aws:iam::*:group/*"
      }
    ]
  })
}

resource "aws_iam_user_policy_attachment" "attach_write" {
  count      = var.enable_write_actions ? 1 : 0
  user       = aws_iam_user.ohlad_connector.name
  policy_arn = aws_iam_policy.ohlad_iam_write[0].arn
}
