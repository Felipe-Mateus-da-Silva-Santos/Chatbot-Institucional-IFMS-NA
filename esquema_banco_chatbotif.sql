CREATE DATABASE  IF NOT EXISTS `chatbotif` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;
USE `chatbotif`;
-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: chatbotif
-- ------------------------------------------------------
-- Server version	8.0.46

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `avaliacoes_sus`
--

DROP TABLE IF EXISTS `avaliacoes_sus`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `avaliacoes_sus` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `usuario_id` int unsigned DEFAULT NULL,
  `q1` tinyint unsigned DEFAULT NULL,
  `q2` tinyint unsigned DEFAULT NULL,
  `q3` tinyint unsigned DEFAULT NULL,
  `q4` tinyint unsigned DEFAULT NULL,
  `q5` tinyint unsigned DEFAULT NULL,
  `q6` tinyint unsigned DEFAULT NULL,
  `q7` tinyint unsigned DEFAULT NULL,
  `q8` tinyint unsigned DEFAULT NULL,
  `q9` tinyint unsigned DEFAULT NULL,
  `q10` tinyint unsigned DEFAULT NULL,
  `pontuacao` decimal(5,2) DEFAULT NULL,
  `respondido_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_sus_usuario` (`usuario_id`),
  CONSTRAINT `fk_sus_usuario` FOREIGN KEY (`usuario_id`) REFERENCES `usuarios` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `conversas`
--

DROP TABLE IF EXISTS `conversas`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `conversas` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `usuario_id` int unsigned NOT NULL,
  `status_id` tinyint unsigned NOT NULL,
  `canal` enum('web','whatsapp','telegram','outro') NOT NULL DEFAULT 'web',
  `iniciada_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `encerrada_em` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_conv_usuario` (`usuario_id`,`iniciada_em`),
  KEY `idx_conv_status` (`status_id`),
  CONSTRAINT `fk_conv_status` FOREIGN KEY (`status_id`) REFERENCES `status_atendimento` (`id`),
  CONSTRAINT `fk_conv_usuario` FOREIGN KEY (`usuario_id`) REFERENCES `usuarios` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `conversas_status_historico`
--

DROP TABLE IF EXISTS `conversas_status_historico`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `conversas_status_historico` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `conversa_id` bigint unsigned NOT NULL,
  `status_id` tinyint unsigned NOT NULL,
  `alterado_por` enum('sistema','usuario','atendente') NOT NULL DEFAULT 'sistema',
  `observacao` varchar(255) DEFAULT NULL,
  `alterado_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_hist_status` (`status_id`),
  KEY `idx_hist_conversa` (`conversa_id`,`alterado_em`),
  CONSTRAINT `fk_hist_conversa` FOREIGN KEY (`conversa_id`) REFERENCES `conversas` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_hist_status` FOREIGN KEY (`status_id`) REFERENCES `status_atendimento` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=33 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `logs_erros`
--

DROP TABLE IF EXISTS `logs_erros`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `logs_erros` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `conversa_id` bigint unsigned DEFAULT NULL,
  `mensagem_id` bigint unsigned DEFAULT NULL,
  `nivel` enum('info','aviso','erro','critico') NOT NULL DEFAULT 'erro',
  `componente` varchar(60) NOT NULL,
  `descricao` varchar(500) NOT NULL,
  `detalhes` text,
  `resolvido` tinyint(1) NOT NULL DEFAULT '0',
  `criado_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_log_conversa` (`conversa_id`),
  KEY `fk_log_mensagem` (`mensagem_id`),
  KEY `idx_log_nivel` (`nivel`,`criado_em`),
  KEY `idx_log_componente` (`componente`),
  CONSTRAINT `fk_log_conversa` FOREIGN KEY (`conversa_id`) REFERENCES `conversas` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_log_mensagem` FOREIGN KEY (`mensagem_id`) REFERENCES `mensagens` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `mensagens`
--

DROP TABLE IF EXISTS `mensagens`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `mensagens` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `conversa_id` bigint unsigned NOT NULL,
  `remetente` enum('usuario','chatbot','atendente') NOT NULL,
  `conteudo` text NOT NULL,
  `criado_em` datetime(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `fontes_recuperadas` json DEFAULT NULL,
  `tempo_resposta_ms` int unsigned DEFAULT NULL,
  `modelo` varchar(80) DEFAULT NULL,
  `avaliacao_resposta` enum('correta','parcial','incorreta') DEFAULT NULL,
  `avaliada_por` varchar(100) DEFAULT NULL,
  `avaliada_em` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_msg_conversa` (`conversa_id`,`criado_em`),
  KEY `idx_msg_avaliacao` (`avaliacao_resposta`),
  CONSTRAINT `fk_msg_conversa` FOREIGN KEY (`conversa_id`) REFERENCES `conversas` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=82 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `status_atendimento`
--

DROP TABLE IF EXISTS `status_atendimento`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `status_atendimento` (
  `id` tinyint unsigned NOT NULL AUTO_INCREMENT,
  `codigo` varchar(30) NOT NULL,
  `descricao` varchar(120) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `codigo` (`codigo`)
) ENGINE=InnoDB AUTO_INCREMENT=7 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `usuarios`
--

DROP TABLE IF EXISTS `usuarios`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `usuarios` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `nome` varchar(120) NOT NULL,
  `email` varchar(150) DEFAULT NULL,
  `perfil` enum('aluno','docente','servidor','visitante') NOT NULL DEFAULT 'aluno',
  `curso` varchar(100) DEFAULT NULL,
  `identificador_canal` varchar(100) DEFAULT NULL,
  `ativo` tinyint(1) NOT NULL DEFAULT '1',
  `criado_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `atualizado_em` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-06 17:36:06
INSERT INTO status_atendimento (codigo, descricao) VALUES
  ('aberto',            'Conversa iniciada, aguardando resposta'),
  ('em_atendimento',    'Chatbot respondendo ao usuário'),
  ('aguardando_humano', 'Encaminhada para atendimento humano (secretaria/docente)'),
  ('resolvido',         'Dúvida do usuário resolvida'),
  ('encerrado',         'Conversa encerrada (inatividade ou pelo usuário)'),
  ('erro',              'Atendimento interrompido por falha do sistema');